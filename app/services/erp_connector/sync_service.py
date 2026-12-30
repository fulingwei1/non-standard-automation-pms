# -*- coding: utf-8 -*-
"""ERP 同步/导入清洗流水线。"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.erp_connector import (
    ErpCleanedRecord,
    ErpCleaningError,
    ErpConnectorConfig,
    ErpSyncBatch,
)
from app.services.erp_connector.cleaning_pipeline import (
    dumps_payload,
    summarize_errors,
    validate_row,
)
from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.constants import (
    BATCH_FAILED,
    BATCH_PARTIAL,
    BATCH_RUNNING,
    BATCH_SUCCESS,
    DOCUMENT_TYPES,
    ERR_DUPLICATE_RECORD,
    MAP_ACCOUNT_SUBJECT,
    MAP_PROJECT,
    SOURCE_MANUAL_IMPORT,
    SOURCE_ONLINE_PULL,
    SOURCE_RERUN,
)
from app.services.erp_connector.mapping_service import ErpMasterMappingService


class ErpSyncService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.mapping_svc = ErpMasterMappingService(db)

    def _batch_no(self) -> str:
        return f"ERPB{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"

    def _get_connector_config(
        self, tenant_id: int, connector_id: Optional[int]
    ) -> Optional[ErpConnectorConfig]:
        if not connector_id:
            return None
        return (
            self.db.query(ErpConnectorConfig)
            .filter(
                ErpConnectorConfig.tenant_id == tenant_id,
                ErpConnectorConfig.id == connector_id,
            )
            .first()
        )

    def run_import(
        self,
        tenant_id: int,
        *,
        connector_type: str,
        document_type: str,
        payload: Any = None,
        connector_id: Optional[int] = None,
        accounting_period: Optional[str] = None,
        use_builtin_template: bool = False,
        source_mode: str = SOURCE_MANUAL_IMPORT,
        operator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if document_type not in DOCUMENT_TYPES:
            raise ValueError(f"不支持的单据类型: {document_type}")

        cfg = self._get_connector_config(tenant_id, connector_id)
        if cfg:
            connector_type = cfg.connector_type
            connection_mode = cfg.connection_mode
            connector = create_connector(
                connector_type,
                base_url=cfg.base_url,
                app_key=cfg.app_key,
                app_secret=cfg.app_secret,
                access_token=cfg.access_token,
                acct_id=cfg.acct_id,
                connection_mode=connection_mode,
            )
            if source_mode == SOURCE_ONLINE_PULL and payload is None:
                use_builtin_template = connection_mode != "ONLINE"
        else:
            connector = create_connector(
                connector_type, connection_mode="OFFLINE"
            )

        rows = connector.fetch_documents(
            document_type,
            payload=payload,
            use_builtin_template=use_builtin_template,
        )
        return self._process_rows(
            tenant_id,
            connector_type=connector_type,
            document_type=document_type,
            rows=rows,
            connector_id=connector_id,
            accounting_period=accounting_period,
            source_mode=source_mode,
            operator_id=operator_id,
        )

    def rerun_batch(
        self,
        tenant_id: int,
        batch_id: int,
        operator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        batch = (
            self.db.query(ErpSyncBatch)
            .filter(
                ErpSyncBatch.tenant_id == tenant_id,
                ErpSyncBatch.id == batch_id,
            )
            .first()
        )
        if not batch:
            raise ValueError("批次不存在")
        errors = (
            self.db.query(ErpCleaningError)
            .filter(
                ErpCleaningError.tenant_id == tenant_id,
                ErpCleaningError.batch_id == batch_id,
                ErpCleaningError.resolved.is_(False),
            )
            .all()
        )
        raw_rows: List[Dict[str, Any]] = []
        import json

        for err in errors:
            if not err.raw_payload_json:
                continue
            try:
                raw_rows.append(json.loads(err.raw_payload_json))
            except (TypeError, ValueError):
                continue
        if not raw_rows:
            raise ValueError("无可重跑的脏数据行")

        connector = create_connector(batch.connector_type, connection_mode="OFFLINE")
        mapped = [connector.map_row(batch.document_type, r) for r in raw_rows]
        for err in errors:
            err.resolved = True
            err.resolved_at = datetime.utcnow()
            err.resolved_by = operator_id
        self.db.commit()

        return self._process_rows(
            tenant_id,
            connector_type=batch.connector_type,
            document_type=batch.document_type,
            rows=mapped,
            connector_id=batch.connector_id,
            accounting_period=batch.accounting_period,
            source_mode=SOURCE_RERUN,
            operator_id=operator_id,
        )

    def _process_rows(
        self,
        tenant_id: int,
        *,
        connector_type: str,
        document_type: str,
        rows: List[Dict[str, Any]],
        connector_id: Optional[int],
        accounting_period: Optional[str],
        source_mode: str,
        operator_id: Optional[int],
    ) -> Dict[str, Any]:
        started = datetime.utcnow()
        batch = ErpSyncBatch(
            tenant_id=tenant_id,
            batch_no=self._batch_no(),
            connector_id=connector_id,
            connector_type=connector_type,
            document_type=document_type,
            source_mode=source_mode,
            accounting_period=accounting_period,
            status=BATCH_RUNNING,
            total_count=len(rows),
            started_at=started,
            created_by=operator_id,
        )
        self.db.add(batch)
        self.db.flush()

        maps = self.mapping_svc.active_code_sets(tenant_id)
        account_map = maps.get(MAP_ACCOUNT_SUBJECT, {})
        project_map = maps.get(MAP_PROJECT, {})
        mapped_accounts = set(account_map.keys())
        mapped_projects = set(project_map.keys())

        existing_hashes = {
            h
            for (h,) in self.db.query(ErpCleanedRecord.source_hash)
            .filter(ErpCleanedRecord.tenant_id == tenant_id)
            .all()
        }

        cleaned_count = 0
        error_count = 0
        duplicate_count = 0
        error_briefs: List[Dict[str, Any]] = []

        for idx, row in enumerate(rows, start=1):
            cleaned, err = validate_row(
                tenant_id=tenant_id,
                connector_type=connector_type,
                document_type=document_type,
                row=row,
                declared_period=accounting_period,
                mapped_accounts=mapped_accounts,
                mapped_projects=mapped_projects,
                existing_hashes=existing_hashes,
                require_account=(document_type == "VOUCHER"),
            )
            if err:
                if err["error_code"] == ERR_DUPLICATE_RECORD:
                    duplicate_count += 1
                error_count += 1
                error_briefs.append(err)
                self.db.add(
                    ErpCleaningError(
                        tenant_id=tenant_id,
                        batch_id=batch.id,
                        row_no=idx,
                        document_type=document_type,
                        document_no=row.get("document_no") or None,
                        error_code=err["error_code"],
                        error_message=err["error_message"],
                        field_name=err.get("field_name"),
                        raw_payload_json=dumps_payload(row.get("raw") or row),
                    )
                )
                continue

            # 填充 PMS 映射码
            acct = cleaned.get("account_code")
            proj = cleaned.get("project_code")
            cleaned["pms_account_code"] = account_map.get(acct) if acct else None
            cleaned["pms_project_code"] = project_map.get(proj) if proj else None

            existing_hashes.add(cleaned["source_hash"])
            self.db.add(
                ErpCleanedRecord(
                    tenant_id=tenant_id,
                    batch_id=batch.id,
                    connector_type=connector_type,
                    document_type=document_type,
                    document_no=cleaned["document_no"],
                    document_date=cleaned["document_date"],
                    accounting_period=cleaned.get("accounting_period"),
                    entity_code=cleaned.get("entity_code"),
                    entity_name=cleaned.get("entity_name"),
                    counterparty_code=cleaned.get("counterparty_code"),
                    counterparty_name=cleaned.get("counterparty_name"),
                    account_code=cleaned.get("account_code"),
                    account_name=cleaned.get("account_name"),
                    pms_account_code=cleaned.get("pms_account_code"),
                    project_code=cleaned.get("project_code"),
                    pms_project_code=cleaned.get("pms_project_code"),
                    material_code=cleaned.get("material_code"),
                    currency=cleaned.get("currency") or "CNY",
                    amount=cleaned.get("amount") or Decimal("0"),
                    debit_amount=cleaned.get("debit_amount"),
                    credit_amount=cleaned.get("credit_amount"),
                    quantity=cleaned.get("quantity"),
                    source_hash=cleaned["source_hash"],
                    raw_payload_json=dumps_payload(cleaned.get("raw") or {}),
                    normalized_json=dumps_payload(
                        {k: v for k, v in cleaned.items() if k != "raw"}
                    ),
                )
            )
            cleaned_count += 1

        total = len(rows)
        pass_rate = Decimal("0")
        if total > 0:
            pass_rate = (Decimal(cleaned_count) / Decimal(total)).quantize(
                Decimal("0.0001")
            )

        if error_count == 0 and cleaned_count > 0:
            status = BATCH_SUCCESS
        elif cleaned_count == 0 and error_count > 0:
            status = BATCH_FAILED
        elif cleaned_count > 0 and error_count > 0:
            status = BATCH_PARTIAL
        else:
            status = BATCH_FAILED if total == 0 else BATCH_SUCCESS

        batch.cleaned_count = cleaned_count
        batch.error_count = error_count
        batch.duplicate_count = duplicate_count
        batch.pass_rate = pass_rate
        batch.status = status
        batch.finished_at = datetime.utcnow()
        batch.error_summary = summarize_errors(error_briefs) if error_briefs else None
        self.db.commit()
        self.db.refresh(batch)
        return self.serialize_batch(batch)

    def list_batches(
        self,
        tenant_id: int,
        *,
        offset: int = 0,
        limit: int = 20,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        query = self.db.query(ErpSyncBatch).filter(
            ErpSyncBatch.tenant_id == tenant_id
        )
        if status:
            query = query.filter(ErpSyncBatch.status == status)
        total = query.count()
        rows = (
            apply_pagination(
                query.order_by(ErpSyncBatch.id.desc()), offset, limit
            ).all()
        )
        return {
            "items": [self.serialize_batch(r) for r in rows],
            "total": total,
            "offset": offset,
            "limit": limit,
        }

    def get_batch(self, tenant_id: int, batch_id: int) -> Optional[ErpSyncBatch]:
        return (
            self.db.query(ErpSyncBatch)
            .filter(
                ErpSyncBatch.tenant_id == tenant_id,
                ErpSyncBatch.id == batch_id,
            )
            .first()
        )

    def list_errors(
        self,
        tenant_id: int,
        batch_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> Dict[str, Any]:
        batch = self.get_batch(tenant_id, batch_id)
        if not batch:
            raise ValueError("批次不存在")
        query = self.db.query(ErpCleaningError).filter(
            ErpCleaningError.tenant_id == tenant_id,
            ErpCleaningError.batch_id == batch_id,
        )
        total = query.count()
        rows = (
            apply_pagination(
                query.order_by(ErpCleaningError.row_no.asc()), offset, limit
            ).all()
        )
        return {
            "items": [self.serialize_error(r) for r in rows],
            "total": total,
            "offset": offset,
            "limit": limit,
        }

    def export_errors_csv(self, tenant_id: int, batch_id: int) -> str:
        data = self.list_errors(tenant_id, batch_id, offset=0, limit=10000)
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=[
                "row_no",
                "document_type",
                "document_no",
                "error_code",
                "error_message",
                "field_name",
                "resolved",
                "raw_payload_json",
            ],
        )
        writer.writeheader()
        for item in data["items"]:
            writer.writerow(
                {
                    "row_no": item["row_no"],
                    "document_type": item.get("document_type") or "",
                    "document_no": item.get("document_no") or "",
                    "error_code": item["error_code"],
                    "error_message": item["error_message"],
                    "field_name": item.get("field_name") or "",
                    "resolved": item["resolved"],
                    "raw_payload_json": item.get("raw_payload_json") or "",
                }
            )
        return buf.getvalue()

    def serialize_batch(self, row: ErpSyncBatch) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "batch_no": row.batch_no,
            "connector_id": row.connector_id,
            "connector_type": row.connector_type,
            "document_type": row.document_type,
            "source_mode": row.source_mode,
            "accounting_period": row.accounting_period,
            "status": row.status,
            "total_count": row.total_count,
            "cleaned_count": row.cleaned_count,
            "error_count": row.error_count,
            "duplicate_count": row.duplicate_count,
            "pass_rate": float(row.pass_rate or 0),
            "pass_rate_pct": round(float(row.pass_rate or 0) * 100, 2),
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "finished_at": row.finished_at.isoformat() if row.finished_at else None,
            "error_summary": row.error_summary,
        }

    def serialize_error(self, row: ErpCleaningError) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "batch_id": row.batch_id,
            "row_no": row.row_no,
            "document_type": row.document_type,
            "document_no": row.document_no,
            "error_code": row.error_code,
            "error_message": row.error_message,
            "field_name": row.field_name,
            "raw_payload_json": row.raw_payload_json,
            "resolved": bool(row.resolved),
        }
