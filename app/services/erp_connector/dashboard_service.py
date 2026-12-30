# -*- coding: utf-8 -*-
"""ERP 连接器工作台顶部指标。"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.erp_connector import (
    ErpCleaningError,
    ErpConnectorConfig,
    ErpSyncBatch,
)


class ErpConnectorDashboardService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def summary(self, tenant_id: int) -> Dict[str, Any]:
        since = datetime.utcnow() - timedelta(days=30)
        connector_count = (
            self.db.query(func.count(ErpConnectorConfig.id))
            .filter(
                ErpConnectorConfig.tenant_id == tenant_id,
                ErpConnectorConfig.enabled.is_(True),
            )
            .scalar()
            or 0
        )
        batches = (
            self.db.query(ErpSyncBatch)
            .filter(
                ErpSyncBatch.tenant_id == tenant_id,
                ErpSyncBatch.created_at >= since,
            )
            .all()
        )
        batch_count = len(batches)
        total_in = sum(int(b.total_count or 0) for b in batches)
        total_ok = sum(int(b.cleaned_count or 0) for b in batches)
        pass_rate = Decimal("0")
        if total_in > 0:
            pass_rate = (Decimal(total_ok) / Decimal(total_in)).quantize(
                Decimal("0.0001")
            )
        pending_errors = (
            self.db.query(func.count(ErpCleaningError.id))
            .filter(
                ErpCleaningError.tenant_id == tenant_id,
                ErpCleaningError.resolved.is_(False),
            )
            .scalar()
            or 0
        )
        return {
            "connector_count": int(connector_count),
            "batch_count_30d": batch_count,
            "pass_rate": float(pass_rate),
            "pass_rate_pct": round(float(pass_rate) * 100, 2),
            "pending_error_count": int(pending_errors),
            "total_input_30d": total_in,
            "total_cleaned_30d": total_ok,
        }
