# -*- coding: utf-8 -*-
"""飞书 RDM 接入编排：Webhook 推送、一键模拟同步与接入概览。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleanedRecord, ErpRdComplianceAlert
from app.services.erp_connector import constants as c
from app.services.erp_connector.payload import parse_payload
from app.services.erp_connector.sync_service import ErpSyncService


def resolve_rd_document(entity: str) -> str:
    key = (entity or "").strip()
    doc = c.RD_ENTITIES.get(key.lower()) or key.upper()
    if doc not in c.RD_DOCUMENT_TYPES:
        raise ValueError(f"不支持的研发实体: {entity}（可选 {', '.join(c.RD_ENTITIES)}）")
    return doc


class RdIntegrationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.sync = ErpSyncService(db)

    def _run(self, tenant_id: int, document_type: str, **kw: Any) -> Dict[str, Any]:
        return self.sync.run_import(
            tenant_id, connector_type=c.CONNECTOR_FEISHU_RDM, document_type=document_type, **kw
        )

    def receive(self, tenant_id: int, bundles: Dict[str, List[Dict[str, Any]]], *,
                connector_id: Optional[int] = None, accounting_period: Optional[str] = None,
                operator_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """接收推送：先整体校验结构，再按立项优先的顺序逐类入库。"""
        if connector_id is not None:
            if self.sync.configs.get(tenant_id, connector_id).connector_type != c.CONNECTOR_FEISHU_RDM:
                raise ValueError("该连接器不是飞书 RDM 类型")
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for entity, rows in bundles.items():
            if rows:
                grouped.setdefault(resolve_rd_document(entity), []).extend(rows)
        if not grouped:
            raise ValueError("推送内容中没有数据行")
        for rows in grouped.values():
            parse_payload(rows)
        return [
            self._run(tenant_id, doc, payload=grouped[doc], connector_id=connector_id,
                      accounting_period=accounting_period, operator_id=operator_id, via_webhook=True)
            for doc in c.RD_DOCUMENT_TYPES if doc in grouped
        ]

    def simulate(self, tenant_id: int, operator_id: Optional[int] = None) -> List[Dict[str, Any]]:
        return [
            self._run(tenant_id, doc, use_builtin_template=True, operator_id=operator_id)
            for doc in c.RD_DOCUMENT_TYPES
        ]

    def overview(self, tenant_id: int) -> Dict[str, Any]:
        rec, alert = ErpCleanedRecord, ErpRdComplianceAlert
        counts = self.db.query(rec.document_type, rec.source_key, func.count(rec.id)).filter(
            rec.tenant_id == tenant_id, rec.connector_type == c.CONNECTOR_FEISHU_RDM,
        ).group_by(rec.document_type, rec.source_key).all()
        alerts = self.db.query(alert.alert_code, alert.source_key, func.count(alert.id)).filter(
            alert.tenant_id == tenant_id, alert.is_active.is_(True),
        ).group_by(alert.alert_code, alert.source_key).all()
        result = {
            scope: {"records": dict.fromkeys(c.RD_DOCUMENT_TYPES, 0),
                    "alerts": dict.fromkeys(c.RD_ALERT_LABELS, 0)}
            for scope in ("live", "sample")
        }
        for bucket, rows in (("records", counts), ("alerts", alerts)):
            for key, source, n in rows:
                target = result["sample" if c.is_sample_source(source) else "live"][bucket]
                target[key] = target.get(key, 0) + n
        return result
