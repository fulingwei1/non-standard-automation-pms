"""租户匹配配置。"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.ap_three_way_match import ApMatchConfig
from app.services.ap_three_way_match.constants import (
    DEFAULT_QTY_TOLERANCE,
    DEFAULT_TOLERANCE_PCT,
)


def get_or_create_config(db: Session, tenant_id: int) -> ApMatchConfig:
    row = (
        db.query(ApMatchConfig)
        .filter(ApMatchConfig.tenant_id == tenant_id)
        .first()
    )
    if row:
        return row
    row = ApMatchConfig(
        tenant_id=tenant_id,
        amount_tolerance_pct=DEFAULT_TOLERANCE_PCT,
        qty_tolerance=DEFAULT_QTY_TOLERANCE,
        block_without_receipt=True,
        require_unique_invoice=True,
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def update_config(db: Session, tenant_id: int, data: dict) -> ApMatchConfig:
    row = get_or_create_config(db, tenant_id)
    for key, value in data.items():
        if value is not None and hasattr(row, key):
            setattr(row, key, value)
    db.flush()
    return row


def tolerance_pct(db: Session, tenant_id: int) -> Decimal:
    cfg = get_or_create_config(db, tenant_id)
    return Decimal(str(cfg.amount_tolerance_pct or DEFAULT_TOLERANCE_PCT))
