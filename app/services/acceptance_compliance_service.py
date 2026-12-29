# -*- coding: utf-8 -*-
"""验收防倒签存证与带条件验收尾款绑定服务。"""

from __future__ import annotations

import csv
import json
import os
from datetime import date, datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.acceptance_compliance import (
    AcceptanceComplianceAuditLog,
    AcceptanceComplianceEvidence,
    ConditionalAcceptanceItem,
    ConditionalAcceptanceRelease,
)
from app.models.user import User
from app.services import acceptance_compliance_conditional as conditional
from app.services.acceptance_compliance_helpers import (
    CUTOFF_RISK_WARNING,
    compute_sha256,
    detect_cutoff_risk,
    evidence_storage_dir,
    require_tenant_id,
    validate_timeline,
    write_audit_log,
)

# 对外保持原导入路径兼容
release_to_response = conditional.release_to_response


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AcceptanceComplianceService:
    """验收合规服务：时间链校验、哈希存证、带条件尾款绑定。"""

    def __init__(self, db: Session):
        self.db = db

    def create_or_update_evidence(
        self,
        user: User,
        *,
        acceptance_order_id: int,
        shipped_at: Optional[date] = None,
        logistics_signed_at: Optional[date] = None,
        sat_completed_at: Optional[date] = None,
        customer_accepted_at: Optional[date] = None,
        finance_review_note: Optional[str] = None,
        project_id: Optional[int] = None,
        order_no: Optional[str] = None,
        file_bytes: Optional[bytes] = None,
        original_filename: Optional[str] = None,
        uploaded_at: Optional[datetime] = None,
    ) -> AcceptanceComplianceEvidence:
        """登记存证；违反时间链硬拦截并写高危审计。"""
        tenant_id = require_tenant_id(user)
        self._assert_timeline(
            user, tenant_id, acceptance_order_id,
            shipped_at, logistics_signed_at, customer_accepted_at, sat_completed_at,
        )
        now = uploaded_at or _utcnow()
        risk_flag, delay_days = detect_cutoff_risk(customer_accepted_at, now)
        self._assert_cutoff_note(
            user, tenant_id, acceptance_order_id, risk_flag, delay_days, finance_review_note,
        )
        document_sha256, file_size, storage_path = self._store_file(
            tenant_id, acceptance_order_id, file_bytes, original_filename,
        )
        row = self._upsert_evidence_row(
            tenant_id=tenant_id, user=user, acceptance_order_id=acceptance_order_id,
            project_id=project_id, order_no=order_no, shipped_at=shipped_at,
            logistics_signed_at=logistics_signed_at, sat_completed_at=sat_completed_at,
            customer_accepted_at=customer_accepted_at, now=now, risk_flag=risk_flag,
            delay_days=delay_days, finance_review_note=finance_review_note,
            document_sha256=document_sha256, original_filename=original_filename,
            file_size=file_size, storage_path=storage_path,
        )
        self._log_evidence_events(
            user, tenant_id, acceptance_order_id, risk_flag, delay_days,
            finance_review_note, customer_accepted_at, now, document_sha256,
        )
        self.db.commit()
        self.db.refresh(row)
        return row

    def _assert_timeline(
        self, user, tenant_id, acceptance_order_id, shipped_at,
        logistics_signed_at, customer_accepted_at, sat_completed_at,
    ) -> None:
        ok, errors = validate_timeline(
            shipped_at, logistics_signed_at, customer_accepted_at, sat_completed_at
        )
        if ok:
            return
        write_audit_log(
            self.db, tenant_id=tenant_id, event_type="TIMELINE_BACKDATE_BLOCKED",
            message="; ".join(errors), severity="CRITICAL", actor_id=user.id,
            acceptance_order_id=acceptance_order_id,
            detail={
                "shipped_at": shipped_at, "logistics_signed_at": logistics_signed_at,
                "sat_completed_at": sat_completed_at,
                "customer_accepted_at": customer_accepted_at, "errors": errors,
            },
        )
        self.db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "TIMELINE_BACKDATE_BLOCKED",
                "message": "验收时间链倒签校验失败，已拦截",
                "errors": errors,
            },
        )

    def _assert_cutoff_note(
        self, user, tenant_id, acceptance_order_id, risk_flag, delay_days, note,
    ) -> None:
        if risk_flag != CUTOFF_RISK_WARNING or (note or "").strip():
            return
        write_audit_log(
            self.db, tenant_id=tenant_id, event_type="CUTOFF_RISK_NOTE_REQUIRED",
            message="跨期延迟上传需填写财务复核说明", severity="WARNING",
            actor_id=user.id, acceptance_order_id=acceptance_order_id,
            detail={"delay_days": delay_days},
        )
        self.db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": CUTOFF_RISK_WARNING,
                "message": "检测到跨期/延迟上传风险，请填写财务复核说明后重试",
                "delay_days": delay_days,
            },
        )

    @staticmethod
    def _store_file(tenant_id, order_id, file_bytes, original_filename):
        if file_bytes is None:
            return None, None, None
        document_sha256 = compute_sha256(file_bytes)
        file_size = len(file_bytes)
        safe_name = original_filename or f"order_{order_id}.bin"
        dest = evidence_storage_dir(tenant_id) / (
            f"{order_id}_{document_sha256[:16]}_{safe_name}"
        )
        dest.write_bytes(file_bytes)
        return document_sha256, file_size, str(dest)

    def _upsert_evidence_row(self, **kwargs):
        tenant_id = kwargs["tenant_id"]
        acceptance_order_id = kwargs["acceptance_order_id"]
        row = (
            self.db.query(AcceptanceComplianceEvidence)
            .filter_by(tenant_id=tenant_id, acceptance_order_id=acceptance_order_id)
            .first()
        )
        if row is None:
            row = AcceptanceComplianceEvidence(
                tenant_id=tenant_id,
                acceptance_order_id=acceptance_order_id,
                created_by=kwargs["user"].id,
            )
            self.db.add(row)
        row.project_id = kwargs["project_id"]
        row.order_no = kwargs["order_no"]
        row.shipped_at = kwargs["shipped_at"]
        row.logistics_signed_at = kwargs["logistics_signed_at"]
        row.sat_completed_at = kwargs["sat_completed_at"]
        row.customer_accepted_at = kwargs["customer_accepted_at"]
        row.uploaded_at = kwargs["now"]
        row.timeline_valid = True
        row.risk_flag = kwargs["risk_flag"]
        row.cutoff_delay_days = kwargs["delay_days"]
        row.finance_review_note = kwargs["finance_review_note"]
        if kwargs["document_sha256"]:
            row.document_sha256 = kwargs["document_sha256"]
            row.original_filename = kwargs["original_filename"]
            row.file_size_bytes = kwargs["file_size"]
            row.storage_path = kwargs["storage_path"]
        return row

    def _log_evidence_events(
        self, user, tenant_id, acceptance_order_id, risk_flag, delay_days,
        finance_review_note, customer_accepted_at, now, document_sha256,
    ) -> None:
        if risk_flag == CUTOFF_RISK_WARNING:
            write_audit_log(
                self.db, tenant_id=tenant_id, event_type=CUTOFF_RISK_WARNING,
                message=f"跨期延迟上传预警，延迟 {delay_days} 天", severity="WARNING",
                actor_id=user.id, acceptance_order_id=acceptance_order_id,
                detail={
                    "customer_accepted_at": customer_accepted_at, "uploaded_at": now,
                    "delay_days": delay_days, "finance_review_note": finance_review_note,
                },
            )
        write_audit_log(
            self.db, tenant_id=tenant_id, event_type="EVIDENCE_UPSERTED",
            message="验收合规存证已登记", severity="INFO", actor_id=user.id,
            acceptance_order_id=acceptance_order_id,
            detail={"document_sha256": document_sha256, "risk_flag": risk_flag},
        )

    async def upload_stamped_document(
        self, user: User, *, acceptance_order_id: int, file: UploadFile,
        shipped_at: Optional[date] = None, logistics_signed_at: Optional[date] = None,
        sat_completed_at: Optional[date] = None, customer_accepted_at: Optional[date] = None,
        finance_review_note: Optional[str] = None, project_id: Optional[int] = None,
        order_no: Optional[str] = None,
    ) -> AcceptanceComplianceEvidence:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传文件为空")
        return self.create_or_update_evidence(
            user, acceptance_order_id=acceptance_order_id, shipped_at=shipped_at,
            logistics_signed_at=logistics_signed_at, sat_completed_at=sat_completed_at,
            customer_accepted_at=customer_accepted_at, finance_review_note=finance_review_note,
            project_id=project_id, order_no=order_no, file_bytes=content,
            original_filename=file.filename,
        )

    def verify_document_hash(
        self, user: User, evidence_id: int,
        expected_sha256: Optional[str] = None, file_bytes: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        row = (
            self.db.query(AcceptanceComplianceEvidence)
            .filter_by(id=evidence_id, tenant_id=tenant_id).first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="存证记录不存在")
        if not row.document_sha256:
            raise HTTPException(status_code=400, detail="该存证尚未登记文档哈希")
        computed = self._resolve_computed_hash(row, expected_sha256, file_bytes)
        matched = computed.lower() == row.document_sha256.lower()
        write_audit_log(
            self.db, tenant_id=tenant_id, event_type="HASH_VERIFY",
            message="哈希验真" + ("通过" if matched else "失败（疑似篡改）"),
            severity="INFO" if matched else "CRITICAL", actor_id=user.id,
            acceptance_order_id=row.acceptance_order_id,
            detail={
                "evidence_id": evidence_id, "stored": row.document_sha256,
                "computed": computed, "matched": matched,
            },
        )
        self.db.commit()
        return {
            "evidence_id": evidence_id, "matched": matched,
            "stored_sha256": row.document_sha256, "computed_sha256": computed,
            "message": "验真通过，文件未被篡改" if matched else "验真失败，哈希不一致",
        }

    @staticmethod
    def _resolve_computed_hash(row, expected_sha256, file_bytes) -> str:
        if file_bytes is not None:
            return compute_sha256(file_bytes)
        if expected_sha256:
            return expected_sha256.lower()
        if row.storage_path and os.path.isfile(row.storage_path):
            return compute_sha256(Path(row.storage_path).read_bytes())
        raise HTTPException(
            status_code=400,
            detail="无法获取文件内容以重算哈希，请上传文件或提供 expected_sha256",
        )

    def list_evidences(
        self, user: User, pagination: PaginationParams,
        keyword: Optional[str] = None, risk_flag: Optional[str] = None,
    ) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        query = self.db.query(AcceptanceComplianceEvidence).filter_by(tenant_id=tenant_id)
        if risk_flag:
            query = query.filter(AcceptanceComplianceEvidence.risk_flag == risk_flag)
        query = apply_keyword_filter(
            query, AcceptanceComplianceEvidence, keyword,
            ["order_no", "original_filename", "document_sha256"],
        )
        total = query.count()
        query = query.order_by(AcceptanceComplianceEvidence.id.desc())
        items = apply_pagination(query, pagination.offset, pagination.limit).all()
        return pagination.to_response(items, total)

    def get_evidence(self, user: User, evidence_id: int) -> AcceptanceComplianceEvidence:
        tenant_id = require_tenant_id(user)
        row = (
            self.db.query(AcceptanceComplianceEvidence)
            .filter_by(id=evidence_id, tenant_id=tenant_id).first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="存证记录不存在")
        return row

    @staticmethod
    def count_open_blocking(items):
        return conditional.count_open_blocking(items)

    def create_conditional_release(self, user: User, **kwargs) -> ConditionalAcceptanceRelease:
        return conditional.create_conditional_release(self.db, user, **kwargs)

    def get_conditional_release(self, user: User, release_id: int) -> ConditionalAcceptanceRelease:
        return conditional.get_conditional_release(self.db, user, release_id)

    def list_conditional_releases(self, user: User, pagination, **kwargs) -> Dict[str, Any]:
        return conditional.list_conditional_releases(self.db, user, pagination, **kwargs)

    def update_item_status(
        self, user: User, item_id: int, *, status_value: Optional[str] = None, **fields: Any,
    ) -> ConditionalAcceptanceItem:
        return conditional.update_item_status(
            self.db, user, item_id, status_value=status_value, **fields
        )

    def update_release_status(
        self, user: User, release_id: int, release_status: str,
        unlock_note: Optional[str] = None,
    ) -> ConditionalAcceptanceRelease:
        return conditional.update_release_status(
            self.db, user, release_id, release_status, unlock_note=unlock_note
        )

    def dashboard_summary(self, user: User) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        evidences = (
            self.db.query(AcceptanceComplianceEvidence).filter_by(tenant_id=tenant_id).all()
        )
        releases = (
            self.db.query(ConditionalAcceptanceRelease)
            .options(joinedload(ConditionalAcceptanceRelease.items))
            .filter_by(tenant_id=tenant_id).all()
        )
        open_blocking = sum(conditional.count_open_blocking(r.items or []) for r in releases)
        return {
            "evidence_total": len(evidences),
            "cutoff_risk_count": sum(1 for e in evidences if e.risk_flag == CUTOFF_RISK_WARNING),
            "timeline_invalid_count": sum(1 for e in evidences if not e.timeline_valid),
            "conditional_total": len(releases),
            "withheld_count": sum(1 for r in releases if r.release_status == "WITHHELD"),
            "ready_for_release_count": sum(
                1 for r in releases if r.release_status == "READY_FOR_RELEASE"
            ),
            "released_count": sum(1 for r in releases if r.release_status == "RELEASED"),
            "open_blocking_items": open_blocking,
        }

    def list_audit_logs(
        self, user: User, pagination: PaginationParams, keyword: Optional[str] = None,
    ) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        query = self.db.query(AcceptanceComplianceAuditLog).filter_by(tenant_id=tenant_id)
        query = apply_keyword_filter(
            query, AcceptanceComplianceAuditLog, keyword, ["event_type", "message", "severity"]
        )
        total = query.count()
        query = query.order_by(AcceptanceComplianceAuditLog.id.desc())
        items = apply_pagination(query, pagination.offset, pagination.limit).all()
        return pagination.to_response(items, total)

    def export_cutoff_worksheet(
        self, user: User, fmt: str = "json"
    ) -> Tuple[str, str, Any]:
        tenant_id = require_tenant_id(user)
        rows = (
            self.db.query(AcceptanceComplianceEvidence)
            .filter_by(tenant_id=tenant_id)
            .order_by(AcceptanceComplianceEvidence.id.asc()).all()
        )
        payload = [
            {
                "evidence_id": r.id, "acceptance_order_id": r.acceptance_order_id,
                "order_no": r.order_no, "project_id": r.project_id,
                "shipped_at": r.shipped_at.isoformat() if r.shipped_at else None,
                "logistics_signed_at": (
                    r.logistics_signed_at.isoformat() if r.logistics_signed_at else None
                ),
                "sat_completed_at": (
                    r.sat_completed_at.isoformat() if r.sat_completed_at else None
                ),
                "customer_accepted_at": (
                    r.customer_accepted_at.isoformat() if r.customer_accepted_at else None
                ),
                "uploaded_at": r.uploaded_at.isoformat() if r.uploaded_at else None,
                "document_sha256": r.document_sha256, "risk_flag": r.risk_flag,
                "cutoff_delay_days": r.cutoff_delay_days,
                "finance_review_note": r.finance_review_note,
                "timeline_valid": r.timeline_valid,
            }
            for r in rows
        ]
        write_audit_log(
            self.db, tenant_id=tenant_id, event_type="CUTOFF_EXPORT",
            message=f"导出收入截止性审计底稿 format={fmt}", severity="INFO",
            actor_id=user.id, detail={"count": len(payload), "format": fmt},
        )
        self.db.commit()
        if fmt.lower() == "csv":
            fieldnames = list(payload[0].keys()) if payload else [
                "evidence_id", "acceptance_order_id", "order_no", "project_id",
                "shipped_at", "logistics_signed_at", "sat_completed_at",
                "customer_accepted_at", "uploaded_at", "document_sha256",
                "risk_flag", "cutoff_delay_days", "finance_review_note", "timeline_valid",
            ]
            buf = StringIO()
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for row in payload:
                writer.writerow(row)
            return "text/csv", "acceptance_cutoff_worksheet.csv", buf.getvalue()
        return (
            "application/json", "acceptance_cutoff_worksheet.json",
            json.dumps(payload, ensure_ascii=False, indent=2),
        )
