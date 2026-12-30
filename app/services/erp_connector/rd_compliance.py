# -*- coding: utf-8 -*-
"""飞书 RDM 研发台账读取与合规红灯维护。

每次入库后对受影响范围整体重算，结果与导入先后顺序无关。
样例数据与真实数据分开判定。
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy.orm import Query, Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.erp_connector import ErpCleanedRecord, ErpRdComplianceAlert, ErpSyncBatch
from app.services.erp_connector import constants as c
from app.services.erp_connector import rd_rules
from app.services.erp_connector.parsing import dumps_payload, loads_payload

Row = Dict[str, Any]


def record_to_row(record: ErpCleanedRecord) -> Row:
    row = loads_payload(record.normalized_json, {})
    row.update(
        id=record.id, batch_id=record.batch_id, document_type=record.document_type,
        document_no=record.document_no, document_date=record.document_date.isoformat(),
        source_key=record.source_key, source_hash=record.source_hash,
    )
    return row


def _scope(query: Query, model: Any, sample: bool) -> Query:
    is_sample = model.source_key.startswith(c.SAMPLE_SOURCE_PREFIX, autoescape=True)
    return query.filter(is_sample if sample else ~is_sample)


def _in_period(query: Query, column: Any, start: Optional[date], end: Optional[date]) -> Query:
    if start:
        query = query.filter(column >= start)
    return query.filter(column <= end) if end else query


def serialize_alert(row: ErpRdComplianceAlert) -> Row:
    return {
        "id": row.id, "batch_id": row.batch_id, "resolved_batch_id": row.resolved_batch_id,
        "alert_code": row.alert_code, "alert_label": c.RD_ALERT_LABELS.get(row.alert_code, row.alert_code),
        "severity": row.severity, "document_type": row.document_type, "document_no": row.document_no,
        "document_date": row.document_date.isoformat(), "project_code": row.project_code,
        "amount_impact": rd_rules.money(row.amount_impact), "message": row.message,
        "detail": loads_payload(row.detail_json, {}), "source_hash": row.source_hash,
        "is_active": bool(row.is_active), "is_sample": c.is_sample_source(row.source_key),
    }


class RdComplianceService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def records(
        self, tenant_id: int, document_type: str, *, sample: bool = False,
        start: Optional[date] = None, end: Optional[date] = None,
    ) -> List[Row]:
        rec = ErpCleanedRecord
        query = self.db.query(rec).filter(
            rec.tenant_id == tenant_id, rec.connector_type == c.CONNECTOR_FEISHU_RDM,
            rec.document_type == document_type,
        )
        query = _in_period(_scope(query, rec, sample), rec.document_date, start, end)
        return [record_to_row(r) for r in query.order_by(rec.id).all()]

    def _alerts(self, tenant_id: int, sample: Optional[bool] = None) -> Query:
        query = self.db.query(ErpRdComplianceAlert).filter(ErpRdComplianceAlert.tenant_id == tenant_id)
        return query if sample is None else _scope(query, ErpRdComplianceAlert, sample)

    def active_alerts(
        self, tenant_id: int, *, start: Optional[date] = None, end: Optional[date] = None
    ) -> List[Row]:
        """真实数据中仍然成立的红灯，按关联记录的业务日期过滤。"""
        alert = ErpRdComplianceAlert
        query = self._alerts(tenant_id, False).filter(alert.is_active.is_(True))
        query = _in_period(query, alert.document_date, start, end)
        return [serialize_alert(a) for a in query.order_by(alert.document_date, alert.id).all()]

    def list_alerts(
        self, tenant_id: int, *, offset: int = 0, limit: int = 20, batch_id: Optional[int] = None,
        alert_code: Optional[str] = None, sample: Optional[bool] = None,
        include_resolved: bool = False, keyword: Optional[str] = None,
    ) -> Tuple[List[Row], int]:
        alert = ErpRdComplianceAlert
        query = self._alerts(tenant_id, sample)
        if batch_id is not None:
            query = query.filter(alert.batch_id == batch_id)
        if alert_code:
            query = query.filter(alert.alert_code == alert_code)
        if not include_resolved:
            query = query.filter(alert.is_active.is_(True))
        query = apply_keyword_filter(query, alert, keyword, ["document_no", "project_code", "message"])
        total = query.count()
        rows = apply_pagination(query.order_by(alert.id.desc()), offset, limit).all()
        return [serialize_alert(a) for a in rows], total

    # ---------- 重算 ----------

    def refresh(self, batch: ErpSyncBatch, records: Iterable[ErpCleanedRecord],
                touched_dates: Iterable[date] = ()) -> Tuple[int, int]:
        """重算受本批次影响的红灯，返回 (新增数, 消除数)。"""
        records = list(records)
        if not records:
            return 0, 0
        tenant_id, sample = batch.tenant_id, c.is_sample_source(batch.source_key)
        doc = batch.document_type
        scope = self._alerts(tenant_id, sample)
        alert = ErpRdComplianceAlert
        if doc == c.DOC_RD_TIMESHEET:
            days = {r.document_date for r in records} | set(touched_dates)
            start, end = min(days), max(days)
            rows = self.records(tenant_id, doc, sample=sample, start=start, end=end)
            found = rd_rules.check_timesheets(rows)
            scope = _in_period(scope.filter(alert.document_type == doc), alert.document_date, start, end)
        elif doc == c.DOC_RD_MATERIAL_DISPOSITION:
            found = rd_rules.check_dispositions(self.records(tenant_id, doc, sample=sample))
            scope = scope.filter(alert.document_type == doc)
        else:
            found = rd_rules.check_expenses(
                self.records(tenant_id, c.DOC_RD_EXPENSE_VOUCHER, sample=sample),
                self.records(tenant_id, c.DOC_RD_PROJECT, sample=sample),
            )
            scope = scope.filter(alert.document_type == c.DOC_RD_EXPENSE_VOUCHER)
        return self._reconcile(batch, scope.all(), found)

    def _reconcile(self, batch: ErpSyncBatch, existing: List[ErpRdComplianceAlert],
                   found: List[Row]) -> Tuple[int, int]:
        known = {(a.alert_code, a.source_hash): a for a in existing}
        known.update(self._moved_alerts(batch.tenant_id, found, set(known)))
        opened = 0
        for item in found:
            alert = known.pop((item["alert_code"], item["source_hash"]), None)
            if alert is None:
                alert = ErpRdComplianceAlert(tenant_id=batch.tenant_id, severity="RED")
                self.db.add(alert)
            if not alert.is_active:
                alert.batch_id, alert.is_active, alert.resolved_batch_id = batch.id, True, None
                opened += 1
            self._fill(alert, item)
        closed = [a for a in known.values() if a.is_active]
        for alert in closed:
            alert.is_active, alert.resolved_batch_id = False, batch.id
        return opened, len(closed)

    def _moved_alerts(self, tenant_id: int, found: List[Row], seen: Set[Tuple[str, str]]) -> Dict:
        """记录修订后日期移出原范围时，找回范围外的同一条红灯。"""
        hashes = list({i["source_hash"] for i in found if (i["alert_code"], i["source_hash"]) not in seen})
        moved = {}
        for i in range(0, len(hashes), 500):
            for a in self._alerts(tenant_id).filter(ErpRdComplianceAlert.source_hash.in_(hashes[i:i + 500])):
                moved[(a.alert_code, a.source_hash)] = a
        return moved

    @staticmethod
    def _fill(alert: ErpRdComplianceAlert, item: Row) -> None:
        values = {k: v for k, v in item.items() if k != "detail"}
        values["document_date"] = date.fromisoformat(item["document_date"])
        values["detail_json"] = dumps_payload(item["detail"])
        for name, value in values.items():
            if getattr(alert, name) != value:
                setattr(alert, name, value)
