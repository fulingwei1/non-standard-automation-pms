"""从 material_stock 计算库龄分层与呆滞料识别。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.inventory_tracking import MaterialStock
from app.models.material import Material
from app.services.inventory_aging_impairment.policy import policy_map, rate_for
from app.services.inventory_aging_impairment.rules import (
    aging_bucket,
    aging_days,
    disposal_for,
    infer_stale_reason,
    map_inventory_class,
    money,
    provision_amount,
    summarize_buckets,
    to_date,
)


def _inbound_date(stock: MaterialStock) -> Optional[date]:
    """入库基准日：优先生产日期，其次最近入库日。"""
    prod = to_date(stock.production_date)
    last_in = to_date(stock.last_in_date)
    if prod and last_in:
        return min(prod, last_in)
    return prod or last_in


def _material_class(db: Session, stock: MaterialStock) -> str:
    material = None
    if stock.material_id:
        material = db.get(Material, stock.material_id)
    raw = getattr(material, "material_type", None) if material else None
    return map_inventory_class(raw)


def build_stock_lines(
    db: Session,
    tenant_id: int,
    as_of: date,
    *,
    nrv_by_code: Optional[Dict[str, Decimal]] = None,
    hints: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """按库存台账生成测算行（含库龄、计提、呆滞标记）。"""
    stocks = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tenant_id,
            MaterialStock.quantity > 0,
        )
        .all()
    )
    policies = policy_map(db, tenant_id)
    nrv_by_code = nrv_by_code or {}
    hints = hints or {}
    lines: List[Dict[str, Any]] = []

    for stock in stocks:
        inbound = _inbound_date(stock)
        days = aging_days(inbound, as_of)
        bucket = aging_bucket(days)
        inv_class = _material_class(db, stock)
        qty = Decimal(str(stock.quantity or 0))
        unit = Decimal(str(stock.unit_price or 0))
        book = money(stock.total_value if stock.total_value is not None else qty * unit)
        rate, method = rate_for(policies, inv_class, bucket)
        nrv_raw = nrv_by_code.get(stock.material_code)
        nrv = money(nrv_raw) if nrv_raw is not None else None
        provision = provision_amount(book, rate, nrv, method)
        net = money(book - provision)
        last_issue = to_date(stock.last_out_date)
        hint = hints.get(stock.material_code, {})
        reason = infer_stale_reason(
            aging_bucket_code=bucket,
            last_issue=last_issue,
            as_of=as_of,
            status=stock.status,
            project_cancelled=bool(hint.get("project_cancelled")),
            ecn_leftover=bool(hint.get("ecn_leftover")),
        )
        if hint.get("stale_reason") in {
            "ECN_LEFTOVER",
            "PROJECT_CANCELLED",
            "OVER_PURCHASE",
            "QUALITY_HOLD",
        }:
            reason = hint["stale_reason"]
        advice = disposal_for(reason) if reason else ""
        if hint.get("disposal_advice"):
            advice = hint["disposal_advice"]

        lines.append(
            {
                "material_id": stock.material_id,
                "material_code": stock.material_code,
                "material_name": stock.material_name,
                "inventory_class": inv_class,
                "location": stock.location or "",
                "batch_number": stock.batch_number or "",
                "quantity": qty,
                "unit_cost": unit,
                "book_cost": book,
                "nrv": nrv,
                "inbound_date": inbound,
                "last_issue_date": last_issue,
                "aging_days": days,
                "aging_bucket": bucket,
                "rate": rate,
                "method": method,
                "provision": provision,
                "net_amount": net,
                "is_stale": reason is not None,
                "stale_reason": reason or "",
                "disposal_advice": advice,
            }
        )
    return lines


def aging_summary(
    db: Session,
    tenant_id: int,
    as_of: date,
    *,
    nrv_by_code: Optional[Dict[str, Decimal]] = None,
) -> Dict[str, Any]:
    lines = build_stock_lines(db, tenant_id, as_of, nrv_by_code=nrv_by_code)
    buckets = summarize_buckets(lines)
    stale = [ln for ln in lines if ln["is_stale"]]
    total_book = money(sum((ln["book_cost"] for ln in lines), Decimal("0")))
    total_prov = money(sum((ln["provision"] for ln in lines), Decimal("0")))
    return {
        "as_of_date": as_of.isoformat(),
        "buckets": buckets,
        "line_count": len(lines),
        "stale_count": len(stale),
        "total_book_cost": str(total_book),
        "total_provision": str(total_prov),
        "total_net": str(money(total_book - total_prov)),
        "lines": lines,
        "stale_items": stale,
    }
