# -*- coding: utf-8 -*-
"""销售费用不可变审计日志写入。"""

import json
from decimal import Decimal
from typing import Any, Dict, Optional

from app.models.sales_expense_compliance import SalesExpenseAuditLog, SalesExpenseClaim
from app.models.user import User


def _json_default(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


def claim_snapshot(claim: SalesExpenseClaim) -> str:
    """关键字段快照（写入后审计日志不再变更）。"""
    payload = {
        "claim_no": claim.claim_no,
        "expense_type": claim.expense_type,
        "expense_date": claim.expense_date,
        "amount": claim.amount,
        "project_id": claim.project_id,
        "customer_id": claim.customer_id,
        "invoice_no": claim.invoice_no,
        "status": claim.status,
        "has_redline": claim.has_redline,
        "exception_reason": claim.exception_reason,
    }
    return json.dumps(payload, ensure_ascii=False, default=_json_default)


def write_audit_log(
    db,
    claim: SalesExpenseClaim,
    action: str,
    user: User,
    detail: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> SalesExpenseAuditLog:
    """追加不可变审计日志（仅 insert）。"""
    snapshot = claim_snapshot(claim)
    if extra:
        snapshot = json.dumps(
            {"claim": json.loads(snapshot), "extra": extra},
            ensure_ascii=False,
            default=_json_default,
        )
    log = SalesExpenseAuditLog(
        tenant_id=claim.tenant_id,
        claim_id=claim.id,
        action=action,
        actor_id=user.id,
        actor_name=getattr(user, "real_name", None) or getattr(user, "username", None),
        detail=detail,
        snapshot_json=snapshot,
    )
    db.add(log)
    return log
