# -*- coding: utf-8 -*-
"""ERP 连接器工作台顶部指标。"""

from datetime import datetime, timedelta
from typing import Any, Dict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleaningError, ErpConnectorConfig, ErpSyncBatch
from app.services.erp_connector.sync_service import compute_pass_rate


class ErpConnectorDashboardService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def summary(self, tenant_id: int) -> Dict[str, Any]:
        since = datetime.now() - timedelta(days=30)
        connectors = (
            self.db.query(func.count(ErpConnectorConfig.id))
            .filter(ErpConnectorConfig.tenant_id == tenant_id)
            .scalar()
        )
        batches, total, cleaned, duplicates = (
            self.db.query(
                func.count(ErpSyncBatch.id),
                func.coalesce(func.sum(ErpSyncBatch.total_count), 0),
                func.coalesce(func.sum(ErpSyncBatch.cleaned_count), 0),
                func.coalesce(func.sum(ErpSyncBatch.duplicate_count), 0),
            )
            .filter(ErpSyncBatch.tenant_id == tenant_id, ErpSyncBatch.created_at >= since)
            .one()
        )
        pending = (
            self.db.query(func.count(ErpCleaningError.id))
            .filter(ErpCleaningError.tenant_id == tenant_id, ErpCleaningError.resolved.is_(False))
            .scalar()
        )
        rate = float(compute_pass_rate(int(cleaned), int(total), int(duplicates)))
        return {
            "connector_count": int(connectors or 0),
            "batch_count_30d": int(batches),
            "pass_rate": rate,
            "pass_rate_pct": round(rate * 100, 2),
            "pending_error_count": int(pending or 0),
            "total_input_30d": int(total),
            "total_cleaned_30d": int(cleaned),
        }
