# -*- coding: utf-8 -*-
"""
服务工单管理 - 分配相关
"""
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.service import ServiceTicketCcUser
from app.models.service.enums import (
    ServiceTicketStatusEnum,
    normalized_service_ticket_status_value,
    validate_service_ticket_transition,
)
from app.models.user import User
from app.schemas.service import ServiceTicketAssign, ServiceTicketResponse
from app.services.after_sales.ticket_workflow import (
    append_ticket_timeline,
    apply_ticket_audit_timestamps,
)

from ..access import ensure_project_ids_access_or_raise, ensure_service_ticket_access_or_raise

router = APIRouter()


@router.get("/project-members", response_model=dict, status_code=status.HTTP_200_OK)
def get_project_members_for_ticket(
    *,
    db: Session = Depends(deps.get_db),
    project_ids: str = Query(..., description="项目ID列表，逗号分隔（如：1,2,3）"),
    include_roles: Optional[str] = Query(None, description="包含的角色，逗号分隔（可选）"),
    current_user: User = Depends(security.require_permission("service:read")),
) -> Any:
    """
    获取项目相关人员（用于工单分配）
    根据项目ID列表获取所有相关人员，自动去重
    """
    from app.services.ticket_assignment_service import get_project_members_for_ticket

    # 解析项目ID列表
    try:
        project_id_list = [int(pid.strip()) for pid in project_ids.split(",") if pid.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="项目ID格式错误，应为逗号分隔的数字")

    if not project_id_list:
        raise HTTPException(status_code=400, detail="至少需要一个项目ID")

    ensure_project_ids_access_or_raise(db, current_user, project_id_list)

    # 解析角色列表（可选）
    role_list = None
    if include_roles:
        try:
            role_list = [role.strip() for role in include_roles.split(",") if role.strip()]
        except (ValueError, AttributeError) as e:
            import logging

            logger = logging.getLogger(__name__)
            logger.warning(f"解析角色列表失败: {e}, include_roles: {include_roles}")
            role_list = None

    # 获取项目成员
    members = get_project_members_for_ticket(
        db=db,
        project_ids=project_id_list,
        include_roles=role_list,
        exclude_user_id=current_user.id,  # 排除当前用户
    )

    return {"members": members, "total": len(members)}


@router.get("/{ticket_id}/projects", response_model=dict, status_code=status.HTTP_200_OK)
def get_ticket_related_projects(
    *,
    db: Session = Depends(deps.get_db),
    ticket_id: int,
    current_user: User = Depends(security.require_permission("service:read")),
) -> Any:
    """
    获取工单关联的所有项目
    """
    from app.services.ticket_assignment_service import get_ticket_related_projects

    ensure_service_ticket_access_or_raise(db, current_user, ticket_id)
    projects_data = get_ticket_related_projects(db, ticket_id)

    return projects_data


@router.put(
    "/{ticket_id}/assign", response_model=ServiceTicketResponse, status_code=status.HTTP_200_OK
)
def assign_service_ticket(
    *,
    db: Session = Depends(deps.get_db),
    ticket_id: int,
    assign_in: ServiceTicketAssign,
    current_user: User = Depends(security.require_permission("service:update")),
) -> Any:
    """
    分配服务工单（支持抄送人员）
    """
    ticket = ensure_service_ticket_access_or_raise(db, current_user, ticket_id)

    assignee = db.query(User).filter(User.id == assign_in.assignee_id).first()
    if not assignee:
        raise HTTPException(status_code=404, detail="处理人不存在")

    # 验证抄送人员（如果提供了）
    if assign_in.cc_user_ids:
        for user_id in assign_in.cc_user_ids:
            if not db.query(User).filter(User.id == user_id).first():
                raise HTTPException(status_code=404, detail=f"抄送人员不存在 (ID: {user_id})")

    current_status = normalized_service_ticket_status_value(ticket.status)
    if current_status == ServiceTicketStatusEnum.CLOSED.value:
        raise HTTPException(status_code=400, detail="已结案工单不能再次派工")

    # 派工目标状态：待受理 → ASSIGNED；已派工/处理中仅更新处理人；客户确认后重新处理 → IN_PROGRESS
    if current_status == ServiceTicketStatusEnum.PENDING.value:
        target_status = ServiceTicketStatusEnum.ASSIGNED.value
    elif current_status == ServiceTicketStatusEnum.RESOLVED.value:
        target_status = ServiceTicketStatusEnum.IN_PROGRESS.value
    elif current_status in {
        ServiceTicketStatusEnum.ASSIGNED.value,
        ServiceTicketStatusEnum.IN_PROGRESS.value,
    }:
        target_status = current_status
    else:
        target_status = ServiceTicketStatusEnum.ASSIGNED.value

    if target_status != current_status:
        is_allowed, error_message = validate_service_ticket_transition(
            current_status, target_status
        )
        if not is_allowed:
            raise HTTPException(status_code=400, detail=error_message)

    ticket.assigned_to_id = assign_in.assignee_id
    ticket.assigned_to_name = assignee.real_name or assignee.username
    ticket.assigned_time = datetime.now()
    old_status = current_status
    ticket.status = target_status
    apply_ticket_audit_timestamps(
        ticket, old_status=old_status, new_status=target_status
    )

    append_ticket_timeline(
        ticket,
        event_type="ASSIGNED",
        user_name=current_user.real_name or current_user.username,
        description=f"工单已派工给 {assignee.real_name or assignee.username}",
        extra={"assignee_id": assignee.id, "status": target_status},
    )

    # 更新抄送人员
    cc_users = []
    if assign_in.cc_user_ids is not None:
        # 删除旧的抄送人员
        db.query(ServiceTicketCcUser).filter(ServiceTicketCcUser.ticket_id == ticket_id).delete()

        # 添加新的抄送人员（排除处理人）
        for user_id in assign_in.cc_user_ids:
            if user_id != assign_in.assignee_id:
                cc_user = ServiceTicketCcUser(ticket_id=ticket_id, user_id=user_id)
                db.add(cc_user)
                cc_users.append(cc_user)

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # 发送真实站内通知后再标记抄送通知时间
    try:
        from app.services.service.service_ticket_notifications import (
            send_service_ticket_notification,
        )

        result = send_service_ticket_notification(
            db,
            ticket,
            "assigned",
            actor=current_user,
            extra_user_ids=assign_in.cc_user_ids,
        )
        sent_user_ids = set(result.get("sent_user_ids", []))
        notified_at = datetime.now()
        for cc_user in cc_users:
            if cc_user.user_id in sent_user_ids:
                cc_user.notified_at = notified_at
        if cc_users:
            db.commit()
    except Exception as e:
        import logging

        logging.error(f"发送服务工单派工通知失败: {e}", exc_info=True)

    # 同步SLA监控状态
    try:
        from app.services.sla_service import sync_ticket_to_sla_monitor

        sync_ticket_to_sla_monitor(db, ticket)
    except Exception as e:
        import logging

        logging.error(f"同步SLA监控状态失败: {e}")

    return ticket
