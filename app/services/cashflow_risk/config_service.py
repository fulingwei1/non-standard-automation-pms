# -*- coding: utf-8 -*-
"""租户回款风控配置。"""

from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.cashflow_risk import CfrTenantConfig
from app.services.cashflow_risk.amounts import pct


def get_or_create_config(db: Session, tenant_id: int) -> CfrTenantConfig:
    row = (
        db.query(CfrTenantConfig)
        .filter(CfrTenantConfig.tenant_id == tenant_id)
        .first()
    )
    if row:
        return row
    row = CfrTenantConfig(
        tenant_id=tenant_id,
        annual_capital_cost_rate=Decimal("6.0000"),
        net_margin_redline=Decimal("15.0000"),
        enable_special_ship=True,
        warranty_remind_days=30,
    )
    db.add(row)
    db.flush()
    return row


def update_config(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    annual_capital_cost_rate: Optional[Decimal] = None,
    net_margin_redline: Optional[Decimal] = None,
    enable_special_ship: Optional[bool] = None,
    warranty_remind_days: Optional[int] = None,
) -> CfrTenantConfig:
    row = get_or_create_config(db, tenant_id)
    if annual_capital_cost_rate is not None:
        row.annual_capital_cost_rate = pct(annual_capital_cost_rate)
    if net_margin_redline is not None:
        row.net_margin_redline = pct(net_margin_redline)
    if enable_special_ship is not None:
        row.enable_special_ship = bool(enable_special_ship)
    if warranty_remind_days is not None:
        days = int(warranty_remind_days)
        if days < 1 or days > 365:
            raise ValueError("质保金提醒天数须在 1–365 之间")
        row.warranty_remind_days = days
    row.updated_by = actor_id
    db.flush()
    return row


def serialize_config(row: CfrTenantConfig) -> Dict[str, Any]:
    return {
        "tenant_id": row.tenant_id,
        "annual_capital_cost_rate": float(pct(row.annual_capital_cost_rate)),
        "net_margin_redline": float(pct(row.net_margin_redline)),
        "enable_special_ship": bool(row.enable_special_ship),
        "warranty_remind_days": int(row.warranty_remind_days or 30),
        "updated_by": row.updated_by,
    }
