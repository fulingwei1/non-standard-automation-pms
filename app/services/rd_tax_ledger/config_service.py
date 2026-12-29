# -*- coding: utf-8 -*-
"""租户级研发税务辅助账配置。"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.rd_tax_ledger import RdTaxConfig
from app.services.rd_tax_ledger.constants import (
    DEFAULT_FULL_TIME_RATIO,
    DEFAULT_OTHER_CAP_RATIO,
)


class RdTaxConfigService:
    def __init__(self, db: Session):
        self.db = db

    def get_or_create(self, tenant_id: int) -> RdTaxConfig:
        cfg = (
            self.db.query(RdTaxConfig)
            .filter(RdTaxConfig.tenant_id == tenant_id)
            .first()
        )
        if cfg:
            return cfg
        cfg = RdTaxConfig(
            tenant_id=tenant_id,
            full_time_ratio_threshold=DEFAULT_FULL_TIME_RATIO,
            other_expense_cap_ratio=DEFAULT_OTHER_CAP_RATIO,
            is_active=True,
        )
        self.db.add(cfg)
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    def update(self, tenant_id: int, data: dict) -> RdTaxConfig:
        cfg = self.get_or_create(tenant_id)
        for key in ("full_time_ratio_threshold", "other_expense_cap_ratio", "remark"):
            if key in data and data[key] is not None:
                setattr(cfg, key, data[key])
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    def full_time_threshold(self, tenant_id: int) -> Decimal:
        return Decimal(str(self.get_or_create(tenant_id).full_time_ratio_threshold))

    def other_cap_ratio(self, tenant_id: int) -> Decimal:
        return Decimal(str(self.get_or_create(tenant_id).other_expense_cap_ratio))
