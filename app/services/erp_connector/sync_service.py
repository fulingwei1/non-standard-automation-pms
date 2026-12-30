# -*- coding: utf-8 -*-
"""ERP 同步/导入清洗流水线编排：抽取 → 校验 → 幂等落库 / 死信。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleanedRecord, ErpCleaningError, ErpSyncBatch
from app.services.erp_connector import constants as c
from app.services.erp_connector.cleaning_pipeline import (
    CleaningContext,
    Issue,
    Row,
    assign_line_numbers,
    row_hash,
    summarize_errors,
    validate_row,
)
from app.services.erp_connector.config_service import ErpConnectorConfigService, source_key_for
from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.errors import transaction
from app.services.erp_connector.ledger_service import ErpLedgerService, restore_row, serialize_batch
from app.services.erp_connector.mapping_service import ErpMasterMappingService
from app.services.erp_connector.parsing import dumps_payload, loads_payload, parse_period
from app.services.erp_connector.payload import parse_payload
from app.services.erp_connector.rd_compliance import RdComplianceService
from app.services.erp_connector.templates import template_rows

_RECORD_COLUMNS = (
    "document_no", "line_no", "document_date", "accounting_period", "entity_code",
    "entity_name", "counterparty_type", "counterparty_code", "counterparty_name",
    "pms_counterparty_code", "account_code", "account_name", "pms_account_code",
    "project_code", "pms_project_code", "material_code", "pms_material_code",
    "currency", "direction", "amount", "debit_amount", "credit_amount", "quantity", "summary",
)
_RD_EXTRA_COLUMNS = (
    "employee_code", "employee_name", "approver_code", "approver_name", "approval_status",
    "project_name", "tech_goal", "capitalize_stage", "pick_order_no", "disposition_type",
    "disposition_label", "offset_amount", "attendance_hours", "attendance_diff_flag",
    "mixed_use_alert", "start_date", "end_date",
)
_CONFLICT = "同一批单据正在被其他任务导入，请稍后重试"


def compute_pass_rate(cleaned: int, total: int, duplicates: int) -> Decimal:
    """通过率不计入幂等跳过的重复行。"""
    base = total - duplicates
    if base <= 0:
        return Decimal("1") if total else Decimal("0")
    return (Decimal(cleaned) / Decimal(base)).quantize(Decimal("0.0001"))


def _declared_period(value: Optional[str]) -> Optional[str]:
    if not value or not value.strip():
        return None
    period = parse_period(value)
    if not period:
        raise ValueError("会计期间格式应为 YYYY-MM")
    return period


def _has_payload(payload: Any) -> bool:
    if isinstance(payload, (str, bytes)):
        return bool(payload.strip())
    return bool(payload)


def _covered_errors(errors: List[ErpCleaningError], corrected: List[Row]) -> List[ErpCleaningError]:
    """回传的整改文件带 _row_no 时只关闭对应行，未回传的行保持待处理。"""
    covered = {str(r.get("_row_no") or "").strip() for r in corrected} - {""}
    if not covered:
        return errors
    matched = [e for e in errors if str(e.row_no) in covered]
    if not matched:
        raise ValueError("整改文件中的行号与该批次待处理数据不匹配")
    return matched


class ErpSyncService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.configs = ErpConnectorConfigService(db)
        self.mappings = ErpMasterMappingService(db)
        self.ledger = ErpLedgerService(db)

    def run_import(
        self,
        tenant_id: int,
        *,
        document_type: str,
        connector_type: str = c.CONNECTOR_GENERIC_CSV,
        payload: Any = None,
        connector_id: Optional[int] = None,
        accounting_period: Optional[str] = None,
        default_entity_code: Optional[str] = None,
        use_builtin_template: bool = False,
        source_mode: str = c.SOURCE_MANUAL_IMPORT,
        operator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if document_type not in c.DOCUMENT_TYPES:
            raise ValueError(f"不支持的单据类型: {document_type}")
        if source_mode not in c.IMPORT_SOURCE_MODES:
            raise ValueError(f"不支持的导入方式: {source_mode}")
        period = _declared_period(accounting_period)
        cfg = self.configs.get(tenant_id, connector_id) if connector_id is not None else None
        if cfg is not None:
            if not cfg.enabled:
                raise ValueError("该连接器已停用")
            connector_type = cfg.connector_type
        batch = self._new_batch(
            tenant_id, operator_id, connector_id=cfg.id if cfg else None,
            connector_type=connector_type, source_key=source_key_for(connector_type, cfg),
            document_type=document_type, accounting_period=period, source_mode=source_mode,
            default_entity_code=(default_entity_code or "").strip() or (cfg.acct_id if cfg else None),
        )
        if source_mode == c.SOURCE_ONLINE_PULL:
            if cfg is None:
                raise ValueError("在线拉取需要选择已配置的连接器")
            rows = self._pull(batch, cfg)
            if rows is None:
                return serialize_batch(batch)
        else:
            if not _has_payload(payload):
                if not use_builtin_template:
                    raise ValueError("请上传文件或粘贴 CSV/JSON 数据")
                payload = template_rows(connector_type, document_type)
                batch.source_mode = c.SOURCE_TEMPLATE_SAMPLE
                # 样例数据使用独立来源，避免占用真实单据的幂等键
                batch.source_key = f"SAMPLE:{batch.source_key}"[:200]
            rows = create_connector(connector_type).parse(document_type, payload)
            if not rows:
                raise ValueError("导入内容中没有数据行")
        with transaction(self.db, _CONFLICT):
            self._process(batch, rows)
        return serialize_batch(batch)

    def _pull(self, batch: ErpSyncBatch, cfg) -> Optional[List[Row]]:
        """在线拉取失败时留下一条失败批次。"""
        try:
            return self.configs.build_connector(cfg).pull(batch.document_type, batch.accounting_period)
        except ValueError as exc:
            with transaction(self.db):
                batch.status = c.BATCH_FAILED
                batch.error_summary = str(exc)
                batch.finished_at = datetime.now()
                self.db.add(batch)
            return None

    def rerun_batch(
        self,
        tenant_id: int,
        batch_id: int,
        *,
        payload: Any = None,
        accounting_period: Optional[str] = None,
        operator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """用修正后的数据（缺省为原始脏数据）重跑，原错误在同一事务内关闭。"""
        parent = self.ledger.get_batch(tenant_id, batch_id)
        errors = self.ledger.pending_errors(tenant_id, batch_id)
        if not errors:
            raise ValueError("该批次没有待处理的脏数据")
        if _has_payload(payload):
            corrected = parse_payload(payload)
            errors = _covered_errors(errors, corrected)
            raw_rows = [restore_row(r) for r in corrected]
        else:
            raw_rows = [loads_payload(e.raw_payload_json, {}) for e in errors]
        rows = create_connector(parent.connector_type).parse(parent.document_type, raw_rows)
        if not rows:
            raise ValueError("修正内容中没有数据行")
        batch = self._new_batch(
            tenant_id, operator_id, parent_batch_id=parent.id, connector_id=parent.connector_id,
            connector_type=parent.connector_type, source_key=parent.source_key,
            default_entity_code=parent.default_entity_code, document_type=parent.document_type,
            accounting_period=_declared_period(accounting_period) or parent.accounting_period,
            source_mode=c.SOURCE_RERUN,
        )
        with transaction(self.db, _CONFLICT):
            now = datetime.now()
            for err in errors:
                err.resolved, err.resolved_at, err.resolved_by = True, now, operator_id
            self._process(batch, rows)
        return serialize_batch(batch)

    @staticmethod
    def _new_batch(tenant_id: int, operator_id: Optional[int], **fields: Any) -> ErpSyncBatch:
        now = datetime.now()
        return ErpSyncBatch(
            tenant_id=tenant_id, batch_no=f"ERP{now:%y%m%d%H%M%S}{uuid4().hex[:4].upper()}",
            status=c.BATCH_RUNNING, started_at=now, created_by=operator_id, total_count=0,
            cleaned_count=0, error_count=0, duplicate_count=0, pass_rate=Decimal("0"), **fields,
        )

    def _existing_hashes(self, ctx: CleaningContext, rows: List[Row]) -> Set[str]:
        hashes = list({row_hash(ctx, r) for r in rows if r.get("document_no")})
        found: Set[str] = set()
        for i in range(0, len(hashes), 500):
            found.update(
                h for (h,) in self.db.query(ErpCleanedRecord.source_hash).filter(
                    ErpCleanedRecord.tenant_id == ctx.tenant_id,
                    ErpCleanedRecord.source_hash.in_(hashes[i:i + 500]),
                )
            )
        return found

    def _process(self, batch: ErpSyncBatch, rows: List[Row]) -> None:
        self.db.add(batch)
        self.db.flush()
        assign_line_numbers(batch.document_type, rows)
        ctx = CleaningContext(
            tenant_id=batch.tenant_id, source_key=batch.source_key,
            document_type=batch.document_type, mappings=self.mappings.active_maps(batch.tenant_id),
            declared_period=batch.accounting_period, default_entity_code=batch.default_entity_code,
        )
        ctx.seen_hashes = self._existing_hashes(ctx, rows)
        issues: List[Issue] = []
        cleaned_models: List[ErpCleanedRecord] = []
        for idx, row in enumerate(rows, start=1):
            cleaned, issue = validate_row(ctx, row)
            if issue:
                issues.append(issue)
                self.db.add(self._error(batch, idx, row, issue))
            else:
                model = self._record(batch, cleaned)
                self.db.add(model)
                cleaned_models.append(model)
        self.db.flush()
        alerts = RdComplianceService(self.db).run_for_batch(batch, cleaned_models)
        self._finish(batch, len(rows), issues, alert_count=len(alerts))

    @staticmethod
    def _finish(
        batch: ErpSyncBatch,
        total: int,
        issues: List[Issue],
        *,
        alert_count: int = 0,
    ) -> None:
        duplicates = sum(1 for i in issues if i["error_code"] == c.ERR_DUPLICATE_RECORD)
        errors = len(issues) - duplicates
        cleaned = total - len(issues)
        batch.total_count, batch.cleaned_count = total, cleaned
        batch.error_count, batch.duplicate_count = errors, duplicates
        batch.pass_rate = compute_pass_rate(cleaned, total, duplicates)
        if not errors:
            batch.status = c.BATCH_SUCCESS
        else:
            batch.status = c.BATCH_PARTIAL if cleaned or duplicates else c.BATCH_FAILED
        summary = summarize_errors(issues)
        if alert_count:
            alert_part = f"RD_COMPLIANCE_ALERT={alert_count}"
            summary = f"{summary}; {alert_part}" if summary else alert_part
        batch.error_summary = summary
        batch.finished_at = datetime.now()

    @staticmethod
    def _record(batch: ErpSyncBatch, row: Row) -> ErpCleanedRecord:
        values = {name: row.get(name) for name in _RECORD_COLUMNS}
        extras = {name: row.get(name) for name in _RD_EXTRA_COLUMNS if row.get(name) is not None}
        # date 对象需可 JSON 序列化
        for key in ("start_date", "end_date"):
            if extras.get(key) is not None and hasattr(extras[key], "isoformat"):
                extras[key] = extras[key].isoformat()
        return ErpCleanedRecord(
            tenant_id=batch.tenant_id, batch_id=batch.id, connector_type=batch.connector_type,
            source_key=batch.source_key, document_type=batch.document_type, source_hash=row["source_hash"],
            raw_payload_json=dumps_payload(row.get("raw") or {}),
            normalized_json=dumps_payload({
                **values,
                **extras,
                "is_reversal": bool(row.get("is_reversal")),
            }),
            **values,
        )

    @staticmethod
    def _error(batch: ErpSyncBatch, idx: int, row: Row, issue: Issue) -> ErpCleaningError:
        # 幂等跳过只留痕，不计入待整改
        skipped = issue["error_code"] == c.ERR_DUPLICATE_RECORD
        return ErpCleaningError(
            tenant_id=batch.tenant_id, batch_id=batch.id, row_no=idx,
            document_type=batch.document_type,
            document_no=(row.get("document_no") or "")[:100] or None,
            error_code=issue["error_code"], error_message=issue["error_message"],
            field_name=issue["field_name"],
            unmapped_json=dumps_payload(issue["unmapped"]) if issue.get("unmapped") else None,
            raw_payload_json=dumps_payload(row.get("raw") or {}),
            resolved=skipped, resolved_at=datetime.now() if skipped else None,
        )
