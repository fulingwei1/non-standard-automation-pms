# -*- coding: utf-8 -*-
"""飞书 RDM 批次入库：内容相同幂等跳过，内容变化按修订更新，随后重算合规红灯。"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleanedRecord, ErpSyncBatch
from app.services.erp_connector import constants as c
from app.services.erp_connector.cleaning_pipeline import CleaningContext, Issue, Row, row_hash, validate_row
from app.services.erp_connector.connectors.rdm_fields import RD_EXTRA_FIELDS
from app.services.erp_connector.parsing import dumps_payload, loads_payload, period_of
from app.services.erp_connector.rd_compliance import RdComplianceService

# 映射变化不算业务内容修订
_IGNORED = ("pms_account_code", "pms_project_code", "pms_material_code", "pms_counterparty_code",
            "revised_from_batch_id")


def rd_extras(row: Row) -> Row:
    return {name: row[name] for name in RD_EXTRA_FIELDS if row.get(name) is not None}


def _content(data: Row) -> Row:
    return {k: v for k, v in data.items() if k not in _IGNORED}


class RdBatchIngest:
    def __init__(self, db: Session, batch: ErpSyncBatch, ctx: CleaningContext, rows: List[Row],
                 columns: Tuple[str, ...], build: Callable[[ErpSyncBatch, Row], ErpCleanedRecord]) -> None:
        self.db, self.batch, self.ctx = db, batch, ctx
        self.columns, self.build = columns, build
        self.existing = self._load(rows)
        self.saved: List[ErpCleanedRecord] = []
        self.old_dates: List[date] = []

    def _load(self, rows: List[Row]) -> Dict[str, ErpCleanedRecord]:
        hashes = list({row_hash(self.ctx, r) for r in rows if r.get("document_no")})
        found: Dict[str, ErpCleanedRecord] = {}
        for i in range(0, len(hashes), 500):
            query = self.db.query(ErpCleanedRecord).filter(
                ErpCleanedRecord.tenant_id == self.ctx.tenant_id,
                ErpCleanedRecord.source_hash.in_(hashes[i:i + 500]),
            )
            found.update({r.source_hash: r for r in query})
        return found

    def accept(self, row: Row) -> Optional[Issue]:
        cleaned, issue = validate_row(self.ctx, row)
        if issue:
            return issue
        record = self.build(self.batch, cleaned)
        current = self.existing.get(record.source_hash)
        if current is None:
            self.db.add(record)
            self.saved.append(record)
            return None
        if cleaned.get("date_inferred"):
            cleaned.update(document_date=current.document_date,
                           accounting_period=period_of(current.document_date))
            record = self.build(self.batch, cleaned)
        before, after = loads_payload(current.normalized_json, {}), loads_payload(record.normalized_json, {})
        if _content(before) == _content(after):
            return {"error_code": c.ERR_DUPLICATE_RECORD, "field_name": "document_no",
                    "error_message": f"重复记录 {record.document_no}，内容未变化，已幂等跳过"}
        self._revise(current, record, after)
        return None

    def _revise(self, current: ErpCleanedRecord, record: ErpCleanedRecord, after: Dict[str, Any]) -> None:
        self.old_dates.append(current.document_date)
        after["revised_from_batch_id"] = current.batch_id
        for name in self.columns:
            setattr(current, name, getattr(record, name))
        current.batch_id = self.batch.id
        current.raw_payload_json = record.raw_payload_json
        current.normalized_json = dumps_payload(after)
        self.saved.append(current)

    def finish(self) -> None:
        self.db.flush()
        opened, closed = RdComplianceService(self.db).refresh(self.batch, self.saved, self.old_dates)
        notes = {"RD_REVISED": len(self.old_dates), "RD_ALERT": opened, "RD_ALERT_RESOLVED": closed}
        parts = [self.batch.error_summary] if self.batch.error_summary else []
        parts += [f"{k}={v}" for k, v in notes.items() if v]
        self.batch.error_summary = "; ".join(parts) or None
