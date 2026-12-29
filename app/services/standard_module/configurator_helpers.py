# -*- coding: utf-8 -*-
"""售前配置器辅助：发布模块 enrichment、选型校验、复用率双口径。"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.standard_module import (
    AiModuleVersion,
    AiStandardModule,
    ModuleUsage,
    PUBLISHED_VERSION_STATUS,
)
from app.services.standard_module.cost_service import ModuleCostService
from app.services.standard_module.risk_service import ModuleRiskService


def json_dumps(obj: Any) -> str:
    return json.dumps(obj or {}, ensure_ascii=False, default=str)


def json_safe(value: Any) -> Any:
    """把 Decimal 等值转成可写入 JSON 列的结构。"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value


def sum_labor_hours(labor: Dict[str, Any]) -> float:
    total = 0.0
    for val in labor.values():
        if isinstance(val, dict):
            total += float(val.get("reuse_hours") or val.get("first_design_hours") or 0)
        elif isinstance(val, (int, float)):
            total += float(val)
    return round(total, 2)


def estimate_lead_days(ver: AiModuleVersion, hours: float) -> int:
    cond = ver.conditions_json if isinstance(ver.conditions_json, dict) else {}
    if cond.get("lead_days") is not None:
        return int(cond["lead_days"])
    if hours <= 0:
        return 0
    return max(1, int((hours + 7.999) // 8))


def match_condition_text(ver: AiModuleVersion, text: str) -> bool:
    needle = (text or "").strip().lower()
    if not needle:
        return True
    blobs = [ver.conditions_json, ver.parameters_json, ver.interface_spec_json]
    for blob in blobs:
        try:
            raw = json_dumps(blob) if not isinstance(blob, str) else blob
        except Exception:  # noqa: BLE001
            raw = str(blob or "")
        if needle in (raw or "").lower():
            return True
    return False


def match_module_text(mod: AiStandardModule, text: str) -> bool:
    needle = (text or "").strip().lower()
    hay = " ".join(
        str(x or "")
        for x in (mod.module_name, mod.module_code, mod.description, mod.category)
    ).lower()
    return needle in hay


def usage_dict(row: ModuleUsage) -> Dict[str, Any]:
    return {
        "id": row.id,
        "flow_id": row.flow_id,
        "project_id": row.project_id,
        "station_code": row.station_code,
        "module_id": row.module_id,
        "module_version_id": row.module_version_id,
        "decision": row.decision,
        "quantity": float(row.quantity) if row.quantity is not None else None,
        "parameters_json": row.parameters_json,
        "risk_ack_json": row.risk_ack_json,
        "nonreuse_reason": row.nonreuse_reason,
        "snapshot_json": row.snapshot_json,
        "status": row.status,
    }


def enrich_published(
    db: Session, tenant_id: int, mod: AiStandardModule, ver: AiModuleVersion
) -> Dict[str, Any]:
    cost: Dict[str, Any] = {}
    risks: Dict[str, Any] = {}
    try:
        cost = ModuleCostService(db, tenant_id).get_version_cost(ver.id)
    except Exception:  # noqa: BLE001
        cost = {
            "total_amount": float(mod.ref_cost or 0),
            "price_status": "PENDING_QUOTE",
        }
    try:
        risks = ModuleRiskService(db, tenant_id).get_version_risks(ver.id)
    except Exception:  # noqa: BLE001
        risks = {"high_risk_conditions": []}
    labor = ver.labor_json if isinstance(ver.labor_json, dict) else {}
    hours = sum_labor_hours(labor)
    high = bool(risks.get("high_risk_conditions"))
    return {
        "id": mod.id,
        "module_code": mod.module_code,
        "module_name": mod.module_name,
        "category": mod.category,
        "description": mod.description,
        "ref_cost": (
            cost.get("total_amount")
            if cost.get("total_amount") is not None
            else float(mod.ref_cost or 0)
        ),
        "price_status": cost.get("price_status"),
        "pending_quote_lines": cost.get("pending_quote_lines"),
        "labor_hours": hours,
        "lead_days": estimate_lead_days(ver, hours),
        "published_version_id": ver.id,
        "version_label": ver.version,
        "high_risk": high,
        "risk_summary": {
            "high_risk_count": len(risks.get("high_risk_conditions") or []),
            "cumulative_rework_scrap_cost": risks.get(
                "cumulative_rework_scrap_cost", 0
            ),
        },
    }


def prepare_selection_payload(
    db: Session, tenant_id: int, payload: Dict[str, Any], decision: str
) -> Dict[str, Any]:
    out = dict(payload)
    out["decision"] = decision
    version_id = payload.get("module_version_id")
    module_id = payload.get("module_id")

    if decision in ("FULL_REUSE", "PARAM_TWEAK"):
        if not module_id or not version_id:
            raise HTTPException(
                status_code=400,
                detail="复用选型必须指定已发布模块版本",
            )
        ver = (
            db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == int(version_id),
                AiModuleVersion.tenant_id == tenant_id,
                AiModuleVersion.module_id == int(module_id),
            )
            .first()
        )
        if not ver or ver.status != PUBLISHED_VERSION_STATUS:
            raise HTTPException(
                status_code=400,
                detail="仅可选择已发布(RECOMMENDED)模块版本",
            )
        risks = ModuleRiskService(db, tenant_id).get_version_risks(int(version_id))
        if risks.get("high_risk_conditions"):
            ack = payload.get("risk_ack_json") or {}
            if not (isinstance(ack, dict) and ack.get("acknowledged")):
                raise HTTPException(
                    status_code=400,
                    detail={
                        "message": "高风险模块须确认风险提示后方可选用",
                        "error_code": "RISK_ACK_REQUIRED",
                        "high_risk_conditions": risks["high_risk_conditions"],
                    },
                )
        cost = ModuleCostService(db, tenant_id).get_version_cost(int(version_id))
        labor = ver.labor_json if isinstance(ver.labor_json, dict) else {}
        hours = sum_labor_hours(labor)
        lead = estimate_lead_days(ver, hours)
        out["version_label"] = ver.version
        out["snapshot_json"] = {
            "ref_cost": cost.get("total_amount"),
            "price_status": cost.get("price_status"),
            "pending_quote_lines": cost.get("pending_quote_lines"),
            "labor_hours": hours,
            "lead_days": lead,
            "high_risk": bool(risks.get("high_risk_conditions")),
            "module_name": None,
        }
    elif decision == "CUSTOM_NEW":
        out.setdefault("module_version_id", None)
    return out


def compute_reuse_metrics(
    db: Session,
    tenant_id: int,
    rows: List[ModuleUsage],
    *,
    enrich_costs: bool = False,
) -> Dict[str, Any]:
    if not rows:
        return {
            "station_count": 0,
            "reuse_rate_station": Decimal("0"),
            "reuse_rate_amount": Decimal("0"),
            "total_cost": Decimal("0"),
            "custom_new_count": 0,
            "max_lead_days": 0,
            "pending_quote_count": 0,
            "pending_quote_items": [],
        }
    station_count = len(rows)
    reused = sum(
        1 for r in rows if (r.decision or "").upper() in ("FULL_REUSE", "PARAM_TWEAK")
    )
    custom_new = sum(1 for r in rows if (r.decision or "").upper() == "CUSTOM_NEW")
    reuse_rate_station = Decimal(reused * 100) / Decimal(station_count)
    total_cost = Decimal("0")
    reused_cost = Decimal("0")
    pending_items: List[Dict[str, Any]] = []
    max_lead = 0
    cost_svc = ModuleCostService(db, tenant_id) if enrich_costs else None

    for row in rows:
        cost = Decimal("0")
        pending = False
        lead = 0
        snap = row.snapshot_json if isinstance(row.snapshot_json, dict) else {}
        if snap.get("ref_cost") is not None:
            cost = Decimal(str(snap.get("ref_cost") or 0))
            pending = snap.get("price_status") == "PENDING_QUOTE"
            lead = int(snap.get("lead_days") or 0)
        elif enrich_costs and cost_svc and row.module_version_id:
            try:
                c = cost_svc.get_version_cost(int(row.module_version_id))
                if c.get("total_amount") is not None:
                    cost = Decimal(str(c["total_amount"]))
                pending = c.get("price_status") == "PENDING_QUOTE"
            except Exception:  # noqa: BLE001
                pending = True
        elif row.module_id:
            cost = Decimal("1")
        qty = Decimal(str(row.quantity or 1))
        line = cost * qty
        total_cost += line
        if (row.decision or "").upper() in ("FULL_REUSE", "PARAM_TWEAK"):
            reused_cost += line
        if pending or (row.decision or "").upper() == "CUSTOM_NEW":
            pending_items.append(
                {
                    "usage_id": row.id,
                    "station_code": row.station_code,
                    "decision": row.decision,
                    "module_id": row.module_id,
                }
            )
        max_lead = max(max_lead, lead)

    reuse_rate_amount = (
        (reused_cost * 100 / total_cost) if total_cost > 0 else Decimal("0")
    )
    return {
        "station_count": station_count,
        "reuse_rate_station": reuse_rate_station.quantize(Decimal("0.01")),
        "reuse_rate_amount": reuse_rate_amount.quantize(Decimal("0.01")),
        "total_cost": total_cost.quantize(Decimal("0.01")),
        "custom_new_count": custom_new,
        "max_lead_days": max_lead,
        "pending_quote_count": len(pending_items),
        "pending_quote_items": pending_items,
    }


def resolve_published_version(
    db: Session, tenant_id: int, module_id: int
) -> Optional[AiModuleVersion]:
    mod = (
        db.query(AiStandardModule)
        .filter(
            AiStandardModule.id == module_id,
            AiStandardModule.tenant_id == tenant_id,
        )
        .first()
    )
    if mod and mod.current_version_id:
        ver = (
            db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == mod.current_version_id,
                AiModuleVersion.status == PUBLISHED_VERSION_STATUS,
            )
            .first()
        )
        if ver:
            return ver
    return (
        db.query(AiModuleVersion)
        .filter(
            AiModuleVersion.tenant_id == tenant_id,
            AiModuleVersion.module_id == module_id,
            AiModuleVersion.status == PUBLISHED_VERSION_STATUS,
        )
        .order_by(AiModuleVersion.id.desc())
        .first()
    )
