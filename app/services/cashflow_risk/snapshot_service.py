# -*- coding: utf-8 -*-
"""资金占用测算快照保存与方案对比。"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.cashflow_risk import CfrCapitalOccupationSnapshot
from app.services.cashflow_risk.amounts import money, pct
from app.services.cashflow_risk.calculator import calculate_capital_occupation
from app.services.cashflow_risk.config_service import get_or_create_config


def _dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def calculate_with_tenant_defaults(
    db: Session,
    tenant_id: int,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    cfg = get_or_create_config(db, tenant_id)
    rate = payload.get("annual_capital_cost_rate")
    redline = payload.get("net_margin_redline")
    return calculate_capital_occupation(
        contract_amount=payload.get("contract_amount"),
        total_cost=payload.get("total_cost"),
        payment_scheme=payload.get("payment_scheme"),
        payment_ratios=payload.get("payment_ratios"),
        payment_node_days=payload.get("payment_node_days"),
        payment_types=payload.get("payment_types"),
        cost_schedule=payload.get("cost_schedule"),
        annual_capital_cost_rate=rate if rate is not None else cfg.annual_capital_cost_rate,
        net_margin_redline=redline if redline is not None else cfg.net_margin_redline,
    )


def save_snapshot(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    payload: Dict[str, Any],
    scheme_name: str = "",
    project_id: Optional[int] = None,
    quote_id: Optional[int] = None,
    contract_id: Optional[int] = None,
    result: Optional[Dict[str, Any]] = None,
) -> CfrCapitalOccupationSnapshot:
    result = result or calculate_with_tenant_defaults(db, tenant_id, payload)
    row = CfrCapitalOccupationSnapshot(
        tenant_id=tenant_id,
        project_id=project_id or payload.get("project_id"),
        quote_id=quote_id or payload.get("quote_id"),
        contract_id=contract_id or payload.get("contract_id"),
        scheme_name=scheme_name or result.get("payment_scheme") or "",
        payment_scheme=str(result.get("payment_scheme") or ""),
        input_json=_dumps(payload),
        result_json=_dumps(result),
        peak_occupation=money(result.get("peak_occupation")),
        interest_cost=money(result.get("interest_cost")),
        gross_margin_before=pct(result.get("gross_margin_before")),
        net_margin_after=pct(result.get("net_margin_after")),
        risk_level=str(result.get("risk_level") or "GREEN"),
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    return row


def list_snapshots(
    db: Session,
    tenant_id: int,
    *,
    project_id: Optional[int] = None,
    quote_id: Optional[int] = None,
    limit: int = 50,
) -> List[CfrCapitalOccupationSnapshot]:
    q = db.query(CfrCapitalOccupationSnapshot).filter(
        CfrCapitalOccupationSnapshot.tenant_id == tenant_id
    )
    if project_id is not None:
        q = q.filter(CfrCapitalOccupationSnapshot.project_id == project_id)
    if quote_id is not None:
        q = q.filter(CfrCapitalOccupationSnapshot.quote_id == quote_id)
    return (
        q.order_by(CfrCapitalOccupationSnapshot.id.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )


def get_snapshot(
    db: Session, tenant_id: int, snapshot_id: int
) -> Optional[CfrCapitalOccupationSnapshot]:
    return (
        db.query(CfrCapitalOccupationSnapshot)
        .filter(
            CfrCapitalOccupationSnapshot.tenant_id == tenant_id,
            CfrCapitalOccupationSnapshot.id == snapshot_id,
        )
        .first()
    )


def compare_schemes(
    db: Session,
    tenant_id: int,
    *,
    base_payload: Dict[str, Any],
    schemes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """对比多个付款方案的净毛利差异。"""
    if not schemes:
        raise ValueError("至少提供一个对比方案")
    rows = []
    for item in schemes:
        payload = dict(base_payload)
        payload.update({k: v for k, v in item.items() if k != "scheme_name"})
        result = calculate_with_tenant_defaults(db, tenant_id, payload)
        rows.append(
            {
                "scheme_name": item.get("scheme_name") or result.get("payment_scheme"),
                "payment_scheme": result.get("payment_scheme"),
                "peak_occupation": result.get("peak_occupation"),
                "interest_cost": result.get("interest_cost"),
                "gross_margin_before": result.get("gross_margin_before"),
                "net_margin_after": result.get("net_margin_after"),
                "risk_level": result.get("risk_level"),
                "risk_flags": result.get("risk_flags"),
                "result": result,
            }
        )
    best = max(rows, key=lambda r: Decimal(str(r["net_margin_after"])))
    worst = min(rows, key=lambda r: Decimal(str(r["net_margin_after"])))
    return {
        "items": rows,
        "best_scheme": best["scheme_name"],
        "worst_scheme": worst["scheme_name"],
        "net_margin_spread": float(
            pct(Decimal(str(best["net_margin_after"])) - Decimal(str(worst["net_margin_after"])))
        ),
    }


def serialize_snapshot(row: CfrCapitalOccupationSnapshot) -> Dict[str, Any]:
    try:
        result = json.loads(row.result_json or "{}")
    except Exception:
        result = {}
    try:
        inputs = json.loads(row.input_json or "{}")
    except Exception:
        inputs = {}
    return {
        "id": row.id,
        "project_id": row.project_id,
        "quote_id": row.quote_id,
        "contract_id": row.contract_id,
        "scheme_name": row.scheme_name,
        "payment_scheme": row.payment_scheme,
        "peak_occupation": float(money(row.peak_occupation)),
        "interest_cost": float(money(row.interest_cost)),
        "gross_margin_before": float(pct(row.gross_margin_before)),
        "net_margin_after": float(pct(row.net_margin_after)),
        "risk_level": row.risk_level,
        "input": inputs,
        "result": result,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
