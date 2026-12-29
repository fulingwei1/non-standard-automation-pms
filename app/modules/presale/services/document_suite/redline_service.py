# -*- coding: utf-8 -*-
"""商务合同红线偏离校验。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.modules.presale.models.document_suite import PresaleCommercialRedlineConfig


def _dec(value: Any, default: str = "0") -> Decimal:
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def get_or_create_redline_config(
    db: Session, tenant_id: int
) -> PresaleCommercialRedlineConfig:
    row = (
        db.query(PresaleCommercialRedlineConfig)
        .filter(
            PresaleCommercialRedlineConfig.tenant_id == tenant_id,
            PresaleCommercialRedlineConfig.is_active.is_(True),
        )
        .first()
    )
    if row:
        return row
    row = PresaleCommercialRedlineConfig(tenant_id=tenant_id)
    db.add(row)
    db.flush()
    return row


def serialize_redline_config(row: PresaleCommercialRedlineConfig) -> Dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "min_advance_ratio": float(row.min_advance_ratio),
        "min_pre_ship_collected_ratio": float(row.min_pre_ship_collected_ratio),
        "max_warranty_retention_ratio": float(row.max_warranty_retention_ratio),
        "max_warranty_months": row.max_warranty_months,
        "min_gross_margin": float(row.min_gross_margin),
        "max_penalty_ratio": float(row.max_penalty_ratio),
    }


def _ratio_of(plan: List[Dict[str, Any]], payment_type: str) -> Decimal:
    for item in plan or []:
        if str(item.get("type", "")).upper() == payment_type.upper():
            return _dec(item.get("ratio"))
    return Decimal("0")


def _pre_ship_ratio(plan: List[Dict[str, Any]]) -> Decimal:
    total = Decimal("0")
    for item in plan or []:
        if str(item.get("type", "")).upper() in {"ADVANCE", "DELIVERY"}:
            total += _dec(item.get("ratio"))
    return total


def evaluate_redline_deviations(
    *,
    payment_plan: List[Dict[str, Any]],
    warranty_months: int,
    gross_margin: Optional[Any],
    penalty_ratio: Optional[Any],
    config: PresaleCommercialRedlineConfig,
) -> List[Dict[str, Any]]:
    """输出结构化偏离项：severity / code / message / needs_special_approval。"""
    deviations: List[Dict[str, Any]] = []
    advance = _ratio_of(payment_plan, "ADVANCE")
    warranty_ret = _ratio_of(payment_plan, "WARRANTY")
    pre_ship = _pre_ship_ratio(payment_plan)
    margin = _dec(gross_margin) if gross_margin is not None else None
    penalty = _dec(penalty_ratio) if penalty_ratio is not None else Decimal("0")

    if advance < _dec(config.min_advance_ratio):
        deviations.append(
            {
                "code": "ADVANCE_BELOW_MIN",
                "severity": "HIGH",
                "message": f"预付款 {advance}% 低于红线 {config.min_advance_ratio}%",
                "needs_special_approval": True,
                "actual": float(advance),
                "threshold": float(config.min_advance_ratio),
            }
        )
    if pre_ship < _dec(config.min_pre_ship_collected_ratio):
        deviations.append(
            {
                "code": "PRE_SHIP_COLLECTED_BELOW_MIN",
                "severity": "HIGH",
                "message": (
                    f"发货前累计收款 {pre_ship}% 低于红线 "
                    f"{config.min_pre_ship_collected_ratio}%"
                ),
                "needs_special_approval": True,
                "actual": float(pre_ship),
                "threshold": float(config.min_pre_ship_collected_ratio),
            }
        )
    if warranty_ret > _dec(config.max_warranty_retention_ratio):
        deviations.append(
            {
                "code": "WARRANTY_RETENTION_ABOVE_MAX",
                "severity": "MEDIUM",
                "message": (
                    f"质保金 {warranty_ret}% 高于上限 "
                    f"{config.max_warranty_retention_ratio}%"
                ),
                "needs_special_approval": True,
                "actual": float(warranty_ret),
                "threshold": float(config.max_warranty_retention_ratio),
            }
        )
    if warranty_months > int(config.max_warranty_months):
        deviations.append(
            {
                "code": "WARRANTY_MONTHS_ABOVE_MAX",
                "severity": "MEDIUM",
                "message": (
                    f"质保期 {warranty_months} 月超过标准 "
                    f"{config.max_warranty_months} 月"
                ),
                "needs_special_approval": True,
                "actual": warranty_months,
                "threshold": int(config.max_warranty_months),
            }
        )
    if margin is not None and margin < _dec(config.min_gross_margin):
        deviations.append(
            {
                "code": "GROSS_MARGIN_BELOW_REDLINE",
                "severity": "CRITICAL",
                "message": f"毛利率 {margin}% 低于红线 {config.min_gross_margin}%",
                "needs_special_approval": True,
                "actual": float(margin),
                "threshold": float(config.min_gross_margin),
            }
        )
    if penalty > _dec(config.max_penalty_ratio):
        deviations.append(
            {
                "code": "PENALTY_ABOVE_MAX",
                "severity": "HIGH",
                "message": f"违约金上限 {penalty}% 超过红线 {config.max_penalty_ratio}%",
                "needs_special_approval": True,
                "actual": float(penalty),
                "threshold": float(config.max_penalty_ratio),
            }
        )
    return deviations
