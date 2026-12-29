# -*- coding: utf-8 -*-
"""销售费用审批闭环。"""

from datetime import datetime
from typing import Any, Dict

from fastapi import HTTPException

from app.models.user import User

from .audit import write_audit_log
from .base import SalesExpenseBaseService


class ApprovalOpsMixin(SalesExpenseBaseService):
    """升级审批与普通审批。"""

    def approve_claim(
        self, claim_id: int, data: Dict[str, Any], user: User
    ):
        item = self._get_claim(claim_id, user)
        if item.status not in {"SUBMITTED", "ESCALATED"}:
            raise HTTPException(status_code=400, detail="当前状态不可审批")
        if item.submitted_by == user.id and not getattr(user, "is_superuser", False):
            raise HTTPException(status_code=400, detail="不可审批本人提交的费用单")

        approved = bool(data.get("approved", True))
        remark = data.get("approval_remark")
        item.approved_by = user.id
        item.approved_at = datetime.now()
        item.approval_remark = remark
        if approved:
            item.status = "APPROVED"
            action = "APPROVE"
            detail = "审批通过"
        else:
            item.status = "REJECTED"
            action = "REJECT"
            detail = "审批驳回"
        write_audit_log(self.db, item, action, user, detail=detail)
        self.db.commit()
        self.db.refresh(item)
        return item
