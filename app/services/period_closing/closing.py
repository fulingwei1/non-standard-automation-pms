# -*- coding: utf-8 -*-
"""
会计期间关账状态机。

状态流参考 Odoo account.fiscal.year / ERPNext Period Closing Voucher：
OPEN → CLOSING_CHECK → CLOSED → REOPENED
反关账必须填写原因、审批人、审批时间，并写入追加式审计日志。
"""

import hashlib
import uuid
from datetime import datetime
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.common.pagination import PaginationParams
from app.common.query_filters import apply_pagination
from app.models.period_closing import (
    AccountingPeriod,
    PeriodClosingAuditLog,
)
from app.models.user import User
from app.services.period_closing.checklist import PeriodClosingChecklistService


ALLOWED_TRANSITIONS = {
    "OPEN": {"CLOSING_CHECK", "CLOSED"},
    "CLOSING_CHECK": {"OPEN", "CLOSED"},
    "CLOSED": {"REOPENED"},
    "REOPENED": {"CLOSING_CHECK", "CLOSED"},
}


class PeriodClosingService:
    def __init__(self, db: Session):
        self.db = db

    def list_periods(
        self, tenant_id: int, pagination: PaginationParams
    ) -> Tuple[List[AccountingPeriod], int]:
        q = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id)
            .order_by(AccountingPeriod.period.desc())
        )
        total = q.count()
        items = apply_pagination(q, pagination.offset, pagination.limit).all()
        return items, total

    def get_or_create(
        self, tenant_id: int, period: str, actor: Optional[User] = None
    ) -> AccountingPeriod:
        row = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=period)
            .first()
        )
        if row:
            return row
        year, month = int(period[:4]), int(period[5:7])
        start, end = get_month_range_by_ym(year, month)
        row = AccountingPeriod(
            tenant_id=tenant_id,
            period=period,
            status="OPEN",
            start_date=start,
            end_date=end,
            revision=0,
        )
        self.db.add(row)
        self.db.flush()
        if actor is not None:
            self._audit(
                row,
                actor_id=actor.id,
                action="CREATE",
                from_status=None,
                to_status="OPEN",
                reason="创建会计期间",
            )
        return row

    def get(self, tenant_id: int, period: str) -> AccountingPeriod:
        row = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=period)
            .first()
        )
        if not row:
            raise HTTPException(404, f"会计期间 {period} 不存在")
        return row

    def start_closing_check(self, tenant_id: int, period: str, actor: User):
        row = self.get_or_create(tenant_id, period, actor=actor)
        from_status = row.status
        if row.status != "CLOSING_CHECK":
            self._transition(row, "CLOSING_CHECK")
        report = PeriodClosingChecklistService(self.db).run(row)
        self._audit(
            row,
            actor_id=actor.id,
            action="CLOSING_CHECK",
            from_status=from_status,
            to_status="CLOSING_CHECK",
            reason=(
                f"自检完成，阻断={report['blocker_count']}，"
                f"警告={report['warning_count']}"
            ),
        )
        self.db.commit()
        self.db.refresh(row)
        return row, report

    def close(
        self,
        tenant_id: int,
        period: str,
        actor: User,
        force: bool = False,
        force_note: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> AccountingPeriod:
        row = self.get_or_create(tenant_id, period, actor=actor)
        if row.status == "CLOSED":
            return row

        report = PeriodClosingChecklistService(self.db).run(row)
        if report["blocker_count"] > 0 and not force:
            raise HTTPException(
                409,
                detail={
                    "message": "存在阻断项，禁止直接关账；可提交强制特批意见后关账",
                    "blocker_count": report["blocker_count"],
                },
            )
        if force and report["blocker_count"] > 0:
            if not force_note or not force_note.strip():
                raise HTTPException(422, "强制关账必须填写审批意见")
            row.force_close_note = force_note.strip()

        from_status = row.status
        if from_status not in ("OPEN", "CLOSING_CHECK", "REOPENED"):
            raise HTTPException(409, f"当前状态 {from_status} 不允许关账")
        row.status = "CLOSED"
        row.closed_at = datetime.utcnow()
        row.closed_by = actor.id
        row.revision = (row.revision or 0) + 1
        self._audit(
            row,
            actor_id=actor.id,
            action="FORCE_CLOSE" if force and report["blocker_count"] else "CLOSE",
            from_status=from_status,
            to_status="CLOSED",
            reason=force_note or "关账完成",
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(row)
        return row

    def reopen(
        self,
        tenant_id: int,
        period: str,
        actor: User,
        reason: str,
        approver_id: int,
        request_id: Optional[str] = None,
    ) -> AccountingPeriod:
        row = self.get(tenant_id, period)
        if row.status != "CLOSED":
            raise HTTPException(409, "仅已关账期间可反关账")
        if not reason or not reason.strip():
            raise HTTPException(422, "反关账必须填写原因")
        approver = (
            self.db.query(User)
            .filter_by(id=approver_id, tenant_id=tenant_id, is_active=True)
            .first()
        )
        if not approver:
            raise HTTPException(404, "审批人不存在或不属于当前租户")
        if approver.id == actor.id and not actor.is_superuser:
            raise HTTPException(409, "反关账审批人不能与申请人相同")

        from_status = row.status
        now = datetime.utcnow()
        row.status = "REOPENED"
        row.reopen_reason = reason.strip()
        row.reopen_approver_id = approver.id
        row.reopen_approved_at = now
        row.revision = (row.revision or 0) + 1
        self._audit(
            row,
            actor_id=actor.id,
            action="REOPEN",
            from_status=from_status,
            to_status="REOPENED",
            reason=reason.strip(),
            request_id=request_id,
            approver_id=approver.id,
            approved_at=now,
        )
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_audit_logs(
        self, tenant_id: int, period: str, pagination: PaginationParams
    ):
        row = self.get(tenant_id, period)
        q = (
            self.db.query(PeriodClosingAuditLog)
            .filter_by(tenant_id=tenant_id, period_id=row.id)
            .order_by(PeriodClosingAuditLog.id.desc())
        )
        total = q.count()
        items = apply_pagination(q, pagination.offset, pagination.limit).all()
        return items, total

    def _transition(self, row: AccountingPeriod, to_status: str):
        allowed = ALLOWED_TRANSITIONS.get(row.status, set())
        if to_status not in allowed and row.status != to_status:
            # OPEN/REOPENED 可直接进入 CLOSING_CHECK
            if not (row.status in ("OPEN", "REOPENED") and to_status == "CLOSING_CHECK"):
                if row.status != to_status:
                    raise HTTPException(
                        409, f"不允许从 {row.status} 转换到 {to_status}"
                    )
        from_status = row.status
        row.status = to_status
        row.revision = (row.revision or 0) + 1
        return from_status

    def _audit(
        self,
        period: AccountingPeriod,
        actor_id: int,
        action: str,
        from_status: Optional[str],
        to_status: Optional[str],
        reason: str,
        request_id: Optional[str] = None,
        approver_id: Optional[int] = None,
        approved_at: Optional[datetime] = None,
    ):
        rid = request_id or str(uuid.uuid4())
        existing = (
            self.db.query(PeriodClosingAuditLog)
            .filter_by(tenant_id=period.tenant_id, request_id=rid)
            .first()
        )
        if existing:
            return existing
        digest = hashlib.sha256(
            f"{period.id}|{action}|{from_status}|{to_status}|{reason}|{rid}".encode()
        ).hexdigest()
        log = PeriodClosingAuditLog(
            tenant_id=period.tenant_id,
            period_id=period.id,
            actor_id=actor_id or 0,
            action=action,
            from_status=from_status,
            to_status=to_status,
            reason=reason or "",
            request_id=rid,
            payload_digest=digest,
            approver_id=approver_id,
            approved_at=approved_at,
        )
        self.db.add(log)
        self.db.flush()
        return log
