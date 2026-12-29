# -*- coding: utf-8 -*-
"""产能借调/外包申请接入统一审批引擎。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.approval import ApprovalInstance, ApprovalTask
from app.models.capacity_load_loop import CapacityStaffingRequest
from app.services.capacity_load_loop.errors import CapacityLoadError

TEMPLATE_CODE = "CAPACITY_STAFFING_APPROVAL"
ENTITY_TYPE = "CAPACITY_STAFFING"


def _ensure_staffing_approver_node(db: Session, tenant_id: int) -> None:
    """保证产能调配节点有明确审批人，避免无审批人时被引擎跳过并自动通过。"""
    from app.models.approval import ApprovalNodeDefinition, ApprovalTemplate
    from app.models.user import User
    from app.utils.init_approval_data import init_approval_workflow_seeds

    template = (
        db.query(ApprovalTemplate)
        .filter(ApprovalTemplate.template_code == TEMPLATE_CODE)
        .first()
    )
    if template is None:
        init_approval_workflow_seeds(db)
        db.flush()
        template = (
            db.query(ApprovalTemplate)
            .filter(ApprovalTemplate.template_code == TEMPLATE_CODE)
            .first()
        )
    if template is None:
        raise CapacityLoadError("产能调配审批模板未配置")

    approver = (
        db.query(User)
        .filter(
            User.is_active.is_(True),
            User.tenant_id == tenant_id,
            User.is_superuser.is_(True),
        )
        .order_by(User.id.asc())
        .first()
    )
    if approver is None:
        approver = (
            db.query(User)
            .filter(User.username == "admin", User.is_active.is_(True))
            .first()
        )
    if approver is None:
        raise CapacityLoadError("未找到产能调配审批人")

    nodes = (
        db.query(ApprovalNodeDefinition)
        .filter(ApprovalNodeDefinition.node_code == "CAPACITY_STAFFING_REVIEW")
        .all()
    )
    for node in nodes:
        node.approver_type = "FIXED_USER"
        node.approver_config = {"user_ids": [approver.id]}
    db.flush()


def submit_to_approval_engine(
    db: Session,
    row: CapacityStaffingRequest,
    actor_id: int,
) -> ApprovalInstance:
    from app.services.approval_engine import ApprovalEngineService

    _ensure_staffing_approver_node(db, row.tenant_id)
    engine = ApprovalEngineService(db)
    try:
        return engine.submit(
            template_code=TEMPLATE_CODE,
            entity_type=ENTITY_TYPE,
            entity_id=row.id,
            form_data={
                "request_no": row.request_no,
                "request_type": row.request_type,
                "discipline": row.discipline,
                "hours_per_week": float(row.hours_per_week or 0),
                "estimated_cost": float(row.estimated_cost or 0),
                "to_project_id": row.to_project_id,
            },
            initiator_id=actor_id,
            title=f"产能调配 {row.request_no}",
            summary=f"{row.request_type} / {row.discipline}",
        )
    except ValueError as exc:
        raise CapacityLoadError(str(exc)) from exc


def decide_via_approval_engine(
    db: Session,
    tenant_id: int,
    actor_id: int,
    request_id: int,
    *,
    approved: bool,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    from app.services.approval_engine import ApprovalEngineService
    from app.services.capacity_load_loop.staffing import get_staffing_request

    row = (
        db.query(CapacityStaffingRequest)
        .filter(
            CapacityStaffingRequest.tenant_id == tenant_id,
            CapacityStaffingRequest.id == request_id,
        )
        .first()
    )
    if not row:
        raise CapacityLoadError("申请不存在", 404)
    if row.status != "PENDING":
        raise CapacityLoadError(f"当前状态不可审批: {row.status}")

    instance = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.entity_type == ENTITY_TYPE,
            ApprovalInstance.entity_id == request_id,
            ApprovalInstance.status == "PENDING",
        )
        .order_by(ApprovalInstance.id.desc())
        .first()
    )
    if not instance:
        raise CapacityLoadError("未找到待审批实例，请先提交审批")

    task = (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == instance.id,
            ApprovalTask.assignee_id == actor_id,
            ApprovalTask.status == "PENDING",
        )
        .first()
    )
    if not task:
        raise CapacityLoadError("当前用户不是该申请的审批人", 403)

    engine = ApprovalEngineService(db)
    try:
        if approved:
            engine.approve(task.id, actor_id, comment=note)
        else:
            engine.reject(task.id, actor_id, comment=note or "驳回")
    except ValueError as exc:
        raise CapacityLoadError(str(exc)) from exc
    return get_staffing_request(db, tenant_id, request_id)
