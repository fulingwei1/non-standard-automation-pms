# -*- coding: utf-8 -*-
"""
人事离职安全闭环：停用账号、吊销令牌、待办移交与审计。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.user import User

logger = logging.getLogger(__name__)

PENDING_APPROVAL_STATUSES = ("PENDING", "pending", "IN_PROGRESS", "in_progress")
PENDING_TASK_STATUSES = (
    "PENDING",
    "IN_PROGRESS",
    "TODO",
    "OPEN",
    "pending",
    "in_progress",
    "todo",
    "open",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def revoke_user_access(db: Session, user: User) -> int:
    """停用账号并吊销全部会话 / 刷新令牌。"""
    from app.services.session_service import SessionService

    user.is_active = False
    user.token_revoked_at = _utcnow()
    try:
        return SessionService.revoke_all_sessions(db, user.id)
    except Exception as exc:  # pragma: no cover - 会话表缺失时降级
        logger.warning("revoke_all_sessions failed for user_id=%s: %s", user.id, exc)
        return 0


def deactivate_bound_users_and_revoke(
    db: Session,
    *,
    employee_id: int,
    actor_id: Optional[int] = None,
) -> Dict[str, int]:
    """停用员工绑定的全部账号并吊销令牌。"""
    bound_users = (
        db.query(User)
        .filter(User.employee_id == employee_id, User.is_active.is_(True))
        .all()
    )
    deactivated = 0
    revoked = 0
    for user in bound_users:
        revoked += revoke_user_access(db, user)
        deactivated += 1
    if actor_id is not None:
        logger.info(
            "deactivated %s users for employee_id=%s by actor_id=%s",
            deactivated,
            employee_id,
            actor_id,
        )
    return {
        "deactivated_user_count": deactivated,
        "revoked_session_count": revoked,
    }


def _resolve_user_for_employee(db: Session, employee_id: int) -> Optional[User]:
    return (
        db.query(User)
        .filter(User.employee_id == employee_id, User.is_active.is_(True))
        .order_by(User.id.asc())
        .first()
    )


def _transfer_approval_tasks(
    db: Session, from_user_id: int, to_user: User
) -> int:
    try:
        from app.models.approval.task import ApprovalTask
    except Exception:
        return 0

    tasks = (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.assignee_id == from_user_id,
            ApprovalTask.status.in_(PENDING_APPROVAL_STATUSES),
        )
        .all()
    )
    for task in tasks:
        if getattr(task, "original_assignee_id", None) is None:
            task.original_assignee_id = from_user_id
        task.assignee_id = to_user.id
        task.assignee_name = to_user.display_name
        if hasattr(task, "assignee_type"):
            task.assignee_type = "TRANSFERRED"
    return len(tasks)


def _transfer_unified_tasks(
    db: Session, from_user_id: int, to_user: User
) -> int:
    try:
        from app.models.task_center import TaskUnified
    except Exception:
        return 0

    tasks = (
        db.query(TaskUnified)
        .filter(
            TaskUnified.assignee_id == from_user_id,
            TaskUnified.status.in_(PENDING_TASK_STATUSES),
        )
        .all()
    )
    for task in tasks:
        task.assignee_id = to_user.id
        if hasattr(task, "assignee_name"):
            task.assignee_name = to_user.display_name
    return len(tasks)


def _write_handover_audit(
    db: Session,
    *,
    tenant_id: Optional[int],
    from_user_id: int,
    to_user_id: int,
    employee_id: int,
    items_summary: Dict[str, Any],
    actor_id: Optional[int],
) -> None:
    try:
        from app.models.sod_access_review import SodHandoverAuditLog
    except Exception:
        logger.warning("SodHandoverAuditLog unavailable; skip handover audit persist")
        return

    db.add(
        SodHandoverAuditLog(
            tenant_id=tenant_id,
            from_user_id=from_user_id,
            to_user_id=to_user_id,
            employee_id=employee_id,
            items_summary=items_summary,
            created_by=actor_id,
        )
    )


def transfer_pending_work(
    db: Session,
    *,
    from_employee_id: int,
    to_employee_id: int,
    actor_id: Optional[int] = None,
) -> Dict[str, Any]:
    """将离职员工绑定账号下的未完成待办/审批移交到交接人。"""
    from_users: List[User] = (
        db.query(User).filter(User.employee_id == from_employee_id).all()
    )
    to_user = _resolve_user_for_employee(db, to_employee_id)
    if not to_user:
        return {
            "success": False,
            "message": "交接人未绑定可用账号，跳过待办移交",
            "approval_tasks": 0,
            "unified_tasks": 0,
        }

    approval_count = 0
    unified_count = 0
    for from_user in from_users:
        approval_count += _transfer_approval_tasks(db, from_user.id, to_user)
        unified_count += _transfer_unified_tasks(db, from_user.id, to_user)
        _write_handover_audit(
            db,
            tenant_id=from_user.tenant_id,
            from_user_id=from_user.id,
            to_user_id=to_user.id,
            employee_id=from_employee_id,
            items_summary={
                "approval_tasks": approval_count,
                "unified_tasks": unified_count,
                "to_employee_id": to_employee_id,
            },
            actor_id=actor_id,
        )

    return {
        "success": True,
        "to_user_id": to_user.id,
        "approval_tasks": approval_count,
        "unified_tasks": unified_count,
    }
