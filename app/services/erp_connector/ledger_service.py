# -*- coding: utf-8 -*-
"""同步批次、清洗结果与脏数据台账查询及导出。"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.erp_connector import ErpCleanedRecord, ErpCleaningError, ErpSyncBatch
from app.services.erp_connector.constants import ERR_DUPLICATE_RECORD, ERROR_LABELS, RD_DOCUMENT_TYPES
from app.services.erp_connector.errors import NotFoundError
from app.services.erp_connector.parsing import loads_payload

Page = Tuple[List[Dict[str, Any]], int]

# 导出 CSV 的说明列，重跑导入时剔除
META_COLUMNS = ("_row_no", "_error_code", "_error_label", "_error_message")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_PLAIN_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
_RECORD_FIELDS = (
    "id", "batch_id", "document_type", "document_no", "line_no", "document_date",
    "accounting_period", "entity_code", "entity_name", "counterparty_type",
    "counterparty_code", "counterparty_name", "pms_counterparty_code", "account_code",
    "account_name", "pms_account_code", "project_code", "pms_project_code",
    "material_code", "pms_material_code", "currency", "direction", "amount",
    "debit_amount", "credit_amount", "quantity", "summary",
)


def safe_cell(value: Any) -> str:
    """防止 CSV 公式注入。"""
    text = "" if value is None else str(value)
    if text.startswith(_FORMULA_PREFIXES) and not _PLAIN_NUMBER.match(text):
        return "'" + text
    return text


def restore_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """去掉说明列并还原防注入前缀。"""
    restored = {}
    for key, value in row.items():
        if key in META_COLUMNS:
            continue
        if isinstance(value, str) and value.startswith("'") and value[1:].startswith(_FORMULA_PREFIXES):
            value = value[1:]
        restored[key] = value
    return restored


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, date):
        return value.isoformat()
    return value


def serialize_batch(row: ErpSyncBatch, pending: Optional[int] = None) -> Dict[str, Any]:
    rate = float(row.pass_rate or 0)
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "batch_no": row.batch_no,
        "parent_batch_id": row.parent_batch_id,
        "connector_id": row.connector_id,
        "connector_type": row.connector_type,
        "source_key": row.source_key,
        "document_type": row.document_type,
        "source_mode": row.source_mode,
        "accounting_period": row.accounting_period,
        "status": row.status,
        "total_count": row.total_count,
        "cleaned_count": row.cleaned_count,
        "error_count": row.error_count,
        "duplicate_count": row.duplicate_count,
        "pending_error_count": row.error_count if pending is None else pending,
        "pass_rate": rate,
        "pass_rate_pct": round(rate * 100, 2),
        "started_at": _plain(row.started_at),
        "finished_at": _plain(row.finished_at),
        "error_summary": row.error_summary,
    }


def serialize_error(row: ErpCleaningError) -> Dict[str, Any]:
    return {
        "id": row.id,
        "batch_id": row.batch_id,
        "row_no": row.row_no,
        "document_type": row.document_type,
        "document_no": row.document_no,
        "error_code": row.error_code,
        "error_message": row.error_message,
        "field_name": row.field_name,
        "raw_payload": loads_payload(row.raw_payload_json, {}),
        "resolved": bool(row.resolved),
    }


def serialize_record(row: ErpCleanedRecord) -> Dict[str, Any]:
    data = {f: _plain(getattr(row, f)) for f in _RECORD_FIELDS}
    if row.document_type in RD_DOCUMENT_TYPES:
        data["rd"] = loads_payload(row.normalized_json, {})
    return data


class ErpLedgerService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _pending_counts(self, tenant_id: int, batch_ids: List[int]) -> Dict[int, int]:
        if not batch_ids:
            return {}
        rows = (
            self.db.query(ErpCleaningError.batch_id, func.count(ErpCleaningError.id))
            .filter(
                ErpCleaningError.tenant_id == tenant_id,
                ErpCleaningError.batch_id.in_(batch_ids),
                ErpCleaningError.resolved.is_(False),
            )
            .group_by(ErpCleaningError.batch_id)
            .all()
        )
        return dict(rows)

    def list_batches(
        self,
        tenant_id: int,
        *,
        offset: int = 0,
        limit: int = 20,
        status: Optional[str] = None,
        document_type: Optional[str] = None,
        connector_type: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Page:
        query = self.db.query(ErpSyncBatch).filter(ErpSyncBatch.tenant_id == tenant_id)
        if status:
            query = query.filter(ErpSyncBatch.status == status)
        if document_type:
            query = query.filter(ErpSyncBatch.document_type == document_type)
        if connector_type:
            query = query.filter(ErpSyncBatch.connector_type == connector_type)
        query = apply_keyword_filter(query, ErpSyncBatch, keyword, ["batch_no", "source_key"])
        total = query.count()
        rows = apply_pagination(query.order_by(ErpSyncBatch.id.desc()), offset, limit).all()
        pending = self._pending_counts(tenant_id, [r.id for r in rows])
        return [serialize_batch(r, pending.get(r.id, 0)) for r in rows], total

    def get_batch(self, tenant_id: int, batch_id: int) -> ErpSyncBatch:
        row = (
            self.db.query(ErpSyncBatch)
            .filter(ErpSyncBatch.tenant_id == tenant_id, ErpSyncBatch.id == batch_id)
            .first()
        )
        if not row:
            raise NotFoundError("批次不存在")
        return row

    def batch_detail(self, tenant_id: int, batch_id: int) -> Dict[str, Any]:
        row = self.get_batch(tenant_id, batch_id)
        return serialize_batch(row, self._pending_counts(tenant_id, [row.id]).get(row.id, 0))

    def _errors(self, tenant_id: int, batch_id: int):
        return (
            self.db.query(ErpCleaningError)
            .filter(ErpCleaningError.tenant_id == tenant_id, ErpCleaningError.batch_id == batch_id)
            .order_by(ErpCleaningError.row_no.asc())
        )

    def pending_errors(self, tenant_id: int, batch_id: int) -> List[ErpCleaningError]:
        return self._errors(tenant_id, batch_id).filter(ErpCleaningError.resolved.is_(False)).all()

    def list_errors(self, tenant_id: int, batch_id: int, *, offset: int = 0, limit: int = 20) -> Page:
        self.get_batch(tenant_id, batch_id)
        query = self._errors(tenant_id, batch_id)
        total = query.count()
        return [serialize_error(r) for r in apply_pagination(query, offset, limit).all()], total

    def list_records(self, tenant_id: int, batch_id: int, *, offset: int = 0, limit: int = 20) -> Page:
        self.get_batch(tenant_id, batch_id)
        query = self.db.query(ErpCleanedRecord).filter(
            ErpCleanedRecord.tenant_id == tenant_id, ErpCleanedRecord.batch_id == batch_id
        )
        total = query.count()
        rows = apply_pagination(query.order_by(ErpCleanedRecord.id), offset, limit).all()
        return [serialize_record(r) for r in rows], total

    def export_errors_csv(self, tenant_id: int, batch_id: int) -> str:
        """导出待整改脏数据：说明列 + 原始列，修改后可直接回传重跑。"""
        self.get_batch(tenant_id, batch_id)
        errors = self.pending_errors(tenant_id, batch_id) or (
            self._errors(tenant_id, batch_id)
            .filter(ErpCleaningError.error_code != ERR_DUPLICATE_RECORD)
            .all()
        )
        payloads = [loads_payload(e.raw_payload_json, {}) for e in errors]
        columns = list(dict.fromkeys(k for p in payloads for k in p if k not in META_COLUMNS))
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([*META_COLUMNS, *(safe_cell(col) for col in columns)])
        for err, payload in zip(errors, payloads):
            meta = [err.row_no, err.error_code, ERROR_LABELS.get(err.error_code, ""), err.error_message]
            writer.writerow([safe_cell(v) for v in (*meta, *(payload.get(col) for col in columns))])
        return "\ufeff" + buf.getvalue()
