# -*- coding: utf-8 -*-
"""IPO 权限矩阵与变更审计底稿导出。"""

import csv
import io
from typing import Any, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from app.models.sod_access_review import (
    SodAccessReviewCampaign,
    SodAccessReviewItem,
    SodExemptionRecord,
    SodHandoverAuditLog,
)
from app.models.user import PermissionAudit, User
from app.services.sod_access_review.guard import SodGuardService

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None


class SodExportService:
    """导出权限矩阵与审计底稿。"""

    def __init__(self, db: Session):
        self.db = db
        self.guard = SodGuardService(db)

    def export_matrix(
        self, tenant_id: Optional[int], fmt: str = "csv"
    ) -> Tuple[bytes, str, str]:
        self.guard.ensure_rules_seeded(tenant_id)
        headers = [
            "user_id",
            "username",
            "real_name",
            "role_ids",
            "permission_codes",
            "sod_conflicts",
        ]
        rows = self._matrix_rows(tenant_id)
        return self._encode(headers, rows, fmt, "sod_permission_matrix")

    def export_audit(
        self, tenant_id: Optional[int], fmt: str = "csv"
    ) -> Tuple[bytes, str, str]:
        headers = ["source", "record_id", "tenant_id", "actor_id", "subject", "detail", "created_at"]
        rows = self._audit_rows(tenant_id)
        return self._encode(headers, rows, fmt, "sod_audit_trail")

    def _matrix_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        query = self.db.query(User).filter(User.is_active.is_(True))
        if tenant_id is not None:
            query = query.filter(User.tenant_id == tenant_id)
        rows: List[List[Any]] = []
        for user in query.order_by(User.id.asc()).all():
            role_ids, perm_codes, _ = self.guard.collect_user_grants(user.id)
            conflicts = self.guard.check_user_role_assignment(user.id, role_ids, tenant_id)
            conflict_codes = ",".join(c["rule_code"] for c in conflicts)
            rows.append(
                [
                    user.id,
                    user.username,
                    user.real_name or "",
                    ",".join(str(i) for i in role_ids),
                    ",".join(perm_codes),
                    conflict_codes,
                ]
            )
        return rows

    def _audit_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        rows: List[List[Any]] = []
        rows.extend(self._exemption_rows(tenant_id))
        rows.extend(self._review_rows(tenant_id))
        rows.extend(self._handover_rows(tenant_id))
        rows.extend(self._permission_audit_rows(tenant_id))
        return rows

    def _exemption_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        query = self.db.query(SodExemptionRecord)
        if tenant_id is not None:
            query = query.filter(SodExemptionRecord.tenant_id == tenant_id)
        result = []
        for row in query.all():
            result.append(
                [
                    "sod_exemption",
                    row.id,
                    row.tenant_id,
                    row.approved_by,
                    f"user:{row.user_id}/rule:{row.rule_id}",
                    row.reason,
                    row.created_at.isoformat() if row.created_at else "",
                ]
            )
        return result

    def _review_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        query = self.db.query(SodAccessReviewItem, SodAccessReviewCampaign).join(
            SodAccessReviewCampaign,
            SodAccessReviewItem.campaign_id == SodAccessReviewCampaign.id,
        )
        if tenant_id is not None:
            query = query.filter(SodAccessReviewCampaign.tenant_id == tenant_id)
        result = []
        for item, campaign in query.all():
            result.append(
                [
                    "sod_review",
                    item.id,
                    campaign.tenant_id,
                    item.reviewed_by,
                    f"campaign:{campaign.id}/user:{item.user_id}",
                    item.status,
                    item.reviewed_at.isoformat() if item.reviewed_at else "",
                ]
            )
        return result

    def _handover_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        query = self.db.query(SodHandoverAuditLog)
        if tenant_id is not None:
            query = query.filter(SodHandoverAuditLog.tenant_id == tenant_id)
        result = []
        for row in query.all():
            result.append(
                [
                    "sod_handover",
                    row.id,
                    row.tenant_id,
                    row.created_by,
                    f"{row.from_user_id}->{row.to_user_id}",
                    str(row.items_summary or {}),
                    row.created_at.isoformat() if row.created_at else "",
                ]
            )
        return result

    def _permission_audit_rows(self, tenant_id: Optional[int]) -> List[List[Any]]:
        query = self.db.query(PermissionAudit)
        if tenant_id is not None:
            query = query.filter(PermissionAudit.tenant_id == tenant_id)
        result = []
        for row in query.all():
            created = getattr(row, "created_at", None)
            result.append(
                [
                    "permission_audit",
                    row.id,
                    row.tenant_id,
                    row.operator_id,
                    f"{row.target_type}:{row.target_id}",
                    row.detail or row.action,
                    created.isoformat() if created else "",
                ]
            )
        return result

    def _encode(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        fmt: str,
        basename: str,
    ) -> Tuple[bytes, str, str]:
        if fmt == "xlsx":
            return self._to_xlsx(headers, rows, basename)
        return self._to_csv(headers, rows, basename)

    def _to_csv(
        self, headers: Sequence[str], rows: Sequence[Sequence[Any]], basename: str
    ) -> Tuple[bytes, str, str]:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(list(headers))
        for row in rows:
            writer.writerow(list(row))
        content = buffer.getvalue().encode("utf-8-sig")
        return content, "text/csv; charset=utf-8", f"{basename}.csv"

    def _to_xlsx(
        self, headers: Sequence[str], rows: Sequence[Sequence[Any]], basename: str
    ) -> Tuple[bytes, str, str]:
        if Workbook is None:
            return self._to_csv(headers, rows, basename)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "export"
        sheet.append(list(headers))
        for row in rows:
            sheet.append(list(row))
        output = io.BytesIO()
        workbook.save(output)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return output.getvalue(), media, f"{basename}.xlsx"
