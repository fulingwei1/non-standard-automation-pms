# -*- coding: utf-8 -*-
"""飞书 RDM 研发合规红灯：清洗入库后确定性规则校验。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpCleanedRecord, ErpRdComplianceAlert, ErpSyncBatch
from app.services.erp_connector import constants as c
from app.services.erp_connector.parsing import dumps_payload, loads_payload

ZERO = Decimal("0")


def _dec(value: Any) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except Exception:
        return ZERO


def _norm(record: ErpCleanedRecord) -> Dict[str, Any]:
    data = loads_payload(record.normalized_json, {}) or {}
    data.setdefault("document_no", record.document_no)
    data.setdefault("project_code", record.project_code)
    data.setdefault("amount", record.amount)
    data.setdefault("quantity", record.quantity)
    data.setdefault("account_code", record.account_code)
    data.setdefault("source_hash", record.source_hash)
    return data


def _alert(
    *,
    code: str,
    message: str,
    document_type: str,
    document_no: Optional[str] = None,
    project_code: Optional[str] = None,
    source_hash: Optional[str] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "alert_code": code,
        "severity": "RED",
        "document_type": document_type,
        "document_no": (document_no or "")[:100] or None,
        "project_code": (project_code or "")[:100] or None,
        "source_hash": source_hash,
        "message": message[:500],
        "detail": detail or {},
    }


def evaluate_rd_compliance(
    *,
    batch_records: Iterable[ErpCleanedRecord],
    tenant_rd_projects: Set[str],
    tenant_dispositions_by_pick: Dict[str, List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """对一批清洗通过的 RDM 记录跑确定性红灯规则。"""
    alerts: List[Dict[str, Any]] = []
    project_codes = set(tenant_rd_projects)

    for record in batch_records:
        if record.document_type not in c.RD_DOCUMENT_TYPES:
            continue
        row = _norm(record)
        doc = record.document_type

        if doc == c.DOC_RD_PROJECT and row.get("project_code"):
            project_codes.add(row["project_code"])

        if doc == c.DOC_RD_TIMESHEET:
            hours = _dec(row.get("quantity") if row.get("quantity") is not None else row.get("amount"))
            attendance = row.get("attendance_hours")
            if attendance is not None and hours > _dec(attendance):
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_TIMESHEET_OVER_ATTENDANCE,
                        message=(
                            f"工时 {hours}h 超过考勤 {attendance}h"
                            f"（员工 {row.get('employee_code')} / {row.get('document_date')}）"
                        ),
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=row.get("project_code"),
                        source_hash=record.source_hash,
                        detail={"hours": str(hours), "attendance_hours": str(attendance)},
                    )
                )
            if row.get("attendance_diff_flag"):
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_TIMESHEET_OVER_ATTENDANCE,
                        message=f"考勤交叉核对差异标记为真：{record.document_no}",
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=row.get("project_code"),
                        source_hash=record.source_hash,
                        detail={"attendance_diff_flag": True},
                    )
                )
            emp = (row.get("employee_code") or "").strip().upper()
            appr = (row.get("approver_code") or "").strip().upper()
            if emp and appr and emp == appr:
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_TIMESHEET_SELF_APPROVE,
                        message=f"工时自审告警：员工与审批人同为 {emp}",
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=row.get("project_code"),
                        source_hash=record.source_hash,
                        detail={"employee_code": emp, "approver_code": appr},
                    )
                )

        if doc == c.DOC_RD_MATERIAL_DISPOSITION:
            pick_no = row.get("pick_order_no") or record.document_no
            disposition = row.get("disposition_type")
            if not disposition:
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_MATERIAL_OPEN_LOOP,
                        message=f"领料单 {pick_no} 缺少五路处置方式，闭环未完成",
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=row.get("project_code"),
                        source_hash=record.source_hash,
                        detail={"pick_order_no": pick_no},
                    )
                )
            if disposition == c.RD_DISPOSITION_PROTOTYPE:
                offset = _dec(row.get("offset_amount"))
                amount = _dec(row.get("amount"))
                # 样机转售场景：存在转售意图但冲减金额不足
                siblings = tenant_dispositions_by_pick.get(pick_no or "", [])
                has_resale = any(
                    s.get("disposition_type") == c.RD_DISPOSITION_RESALE_OFFSET for s in siblings
                )
                if has_resale and offset <= ZERO:
                    alerts.append(
                        _alert(
                            code=c.ALERT_RD_PROTOTYPE_UNOFFSET,
                            message=f"样机转售未冲减研发费用：领料单 {pick_no}",
                            document_type=doc,
                            document_no=record.document_no,
                            project_code=row.get("project_code"),
                            source_hash=record.source_hash,
                            detail={"pick_order_no": pick_no, "amount": str(amount)},
                        )
                    )
            if disposition == c.RD_DISPOSITION_RESALE_OFFSET and _dec(row.get("offset_amount")) <= ZERO:
                if _dec(row.get("amount")) > ZERO:
                    # 转售冲减行自身冲减金额为 0
                    alerts.append(
                        _alert(
                            code=c.ALERT_RD_PROTOTYPE_UNOFFSET,
                            message=f"转售冲减金额为 0：领料单 {pick_no}",
                            document_type=doc,
                            document_no=record.document_no,
                            project_code=row.get("project_code"),
                            source_hash=record.source_hash,
                            detail={"pick_order_no": pick_no},
                        )
                    )

        if doc == c.DOC_RD_EXPENSE_VOUCHER:
            project_code = row.get("project_code")
            if not project_code or project_code not in project_codes:
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_EXPENSE_WITHOUT_PROJECT,
                        message=(
                            f"无立项直接归集研发费用：凭证 {record.document_no}"
                            + (f" / 项目 {project_code}" if project_code else "（缺项目编码）")
                        ),
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=project_code,
                        source_hash=record.source_hash,
                        detail={"account_code": row.get("account_code"), "amount": str(row.get("amount"))},
                    )
                )
            if row.get("mixed_use_alert"):
                alerts.append(
                    _alert(
                        code=c.ALERT_RD_EXPENSE_WITHOUT_PROJECT,
                        message=f"研发费用含非研发混用告警：凭证 {record.document_no}",
                        document_type=doc,
                        document_no=record.document_no,
                        project_code=project_code,
                        source_hash=record.source_hash,
                        detail={"mixed_use_alert": True},
                    )
                )

    return alerts


class RdComplianceService:
    """批次级研发合规告警落库与查询。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def known_rd_project_codes(self, tenant_id: int) -> Set[str]:
        rows = (
            self.db.query(ErpCleanedRecord.project_code)
            .filter(
                ErpCleanedRecord.tenant_id == tenant_id,
                ErpCleanedRecord.connector_type == c.CONNECTOR_FEISHU_RDM,
                ErpCleanedRecord.document_type == c.DOC_RD_PROJECT,
                ErpCleanedRecord.project_code.isnot(None),
            )
            .all()
        )
        return {code for (code,) in rows if code}

    def dispositions_by_pick(self, tenant_id: int) -> Dict[str, List[Dict[str, Any]]]:
        rows = (
            self.db.query(ErpCleanedRecord)
            .filter(
                ErpCleanedRecord.tenant_id == tenant_id,
                ErpCleanedRecord.connector_type == c.CONNECTOR_FEISHU_RDM,
                ErpCleanedRecord.document_type == c.DOC_RD_MATERIAL_DISPOSITION,
            )
            .all()
        )
        by_pick: Dict[str, List[Dict[str, Any]]] = {}
        for record in rows:
            data = _norm(record)
            pick = data.get("pick_order_no") or record.document_no or ""
            by_pick.setdefault(pick, []).append(data)
        return by_pick

    def run_for_batch(self, batch: ErpSyncBatch, records: List[ErpCleanedRecord]) -> List[Dict[str, Any]]:
        if batch.connector_type != c.CONNECTOR_FEISHU_RDM:
            return []
        if not any(r.document_type in c.RD_DOCUMENT_TYPES for r in records):
            return []
        alerts = evaluate_rd_compliance(
            batch_records=records,
            tenant_rd_projects=self.known_rd_project_codes(batch.tenant_id),
            tenant_dispositions_by_pick=self.dispositions_by_pick(batch.tenant_id),
        )
        for item in alerts:
            self.db.add(
                ErpRdComplianceAlert(
                    tenant_id=batch.tenant_id,
                    batch_id=batch.id,
                    alert_code=item["alert_code"],
                    severity=item["severity"],
                    document_type=item.get("document_type"),
                    document_no=item.get("document_no"),
                    project_code=item.get("project_code"),
                    source_hash=item.get("source_hash"),
                    message=item["message"],
                    detail_json=dumps_payload(item.get("detail") or {}),
                )
            )
        return alerts

    def list_alerts(
        self,
        tenant_id: int,
        *,
        batch_id: Optional[int] = None,
        limit: int = 500,
    ) -> List[ErpRdComplianceAlert]:
        q = self.db.query(ErpRdComplianceAlert).filter(ErpRdComplianceAlert.tenant_id == tenant_id)
        if batch_id is not None:
            q = q.filter(ErpRdComplianceAlert.batch_id == batch_id)
        return q.order_by(ErpRdComplianceAlert.id.desc()).limit(limit).all()

    @staticmethod
    def serialize(row: ErpRdComplianceAlert) -> Dict[str, Any]:
        return {
            "id": row.id,
            "batch_id": row.batch_id,
            "alert_code": row.alert_code,
            "alert_label": c.ERROR_LABELS.get(row.alert_code, row.alert_code),
            "severity": row.severity,
            "document_type": row.document_type,
            "document_no": row.document_no,
            "project_code": row.project_code,
            "source_hash": row.source_hash,
            "message": row.message,
            "detail": loads_payload(row.detail_json, {}),
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
