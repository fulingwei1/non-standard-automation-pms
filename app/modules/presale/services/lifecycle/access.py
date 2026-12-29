"""业务可见性、工单参与人以及流程版本。"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import or_
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core.sales_permissions import can_manage_sales_opportunity
from app.models.approval import ApprovalTask
from app.models.sales.leads import Opportunity
from app.models.project import Customer
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket as Ticket
from app.modules.presale.models.lifecycle import PresaleFlow as Flow
from app.modules.presale.services.project_library import (
    allowed,
    tenant,
    enabled,
    library_permissions,
    visible_projects,
)


def demand(db, user, *permissions):
    if user.tenant_id is None or not user.is_active:
        raise HTTPException(403, "需要有效的租户账号")
    for permission in permissions:
        if not allowed(db, user, permission):
            raise HTTPException(403, f"缺少权限 {permission}")


def entry_permissions(db, user):
    """列表、独立待办及新建入口按岗位分别计算，不能用单个菜单码替代操作授权。"""
    demand(db, user)
    library = library_permissions(db, user)
    matches = library["bom"] and allowed(db, user, "acceptance:read")
    intake = allowed(db, user, "quote:create")
    review = allowed(db, user, "presale:manage")
    approve_quote = approval_access(db, user, "QUOTE")
    approve_contract = approval_access(db, user, "CONTRACT")
    approve = approve_quote or approve_contract
    tickets = (
        intake
        or review
        or library["cost"]
        or any(
            allowed(db, user, c)
            for c in (
                "presales:task:read",
                "presales:task:manage",
                "contract:create",
                "contract:sign",
                "project:create",
                "knowledge:read",
            )
        )
    )
    return dict(
        tickets=tickets,
        review=review,
        intake=intake,
        matches=matches,
        plan=matches and library["price"],
        opportunities=intake and allowed(db, user, "opportunity:read"),
        inbox=approve,
        approve_quote=approve_quote,
        approve_contract=approve_contract,
        library=library["archive"] or library["cost"],
        **library,
    )


def flow_permissions(db, user, ticket, flow, member):
    perms = entry_permissions(db, user)
    owner = member and (flow is None or flow.owner_id == user.id)
    can_cost = perms["cost"]
    bom_enabled = enabled(db, user, "bom-material")
    project_visible = False
    if member and flow and flow.project_id and allowed(db, user, "project:read"):
        from app.models.project import Project

        project_visible = (
            visible_projects(db, user).filter(Project.id == flow.project_id).first()
            is not None
        )
    can_pack = project_visible and can_cost and bom_enabled
    can_feedback = (
        project_visible
        and can_cost
        and perms["archive"]
        and allowed(db, user, "acceptance:read")
        and allowed(db, user, "timesheet:read")
    )
    linked = bool(ticket.opportunity_id)
    can_manage = False
    if member and linked and owner:
        try:
            opportunity_for(db, user, ticket)
            can_manage = True
        except ValueError:
            pass
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
    can_contract = member and allowed(db, user, "contract:create")
    can_sign = member and allowed(db, user, "contract:sign")
    sales_access = False
    if member and flow and flow.contract_id:
        from app.models.sales.contracts import Contract
        from app.core.sales_permissions import check_sales_data_permission

        contract = (
            db.query(Contract)
            .filter(tenant(Contract, user), Contract.id == flow.contract_id)
            .first()
        )
        sales_access = bool(
            contract
            and check_sales_data_permission(contract, user, db, "sales_owner_id")
        )
    can_project = (
        can_contract
        and can_cost
        and allowed(db, user, "project:create")
        and bom_enabled
    )
    perms.update(
        owner=owner,
        member=member,
        rfq_request=owner and allowed(db, user, "presale:rfq:request"),
        rfq_read=member and allowed(db, user, "presale:rfq:read"),
        rfq_apply=owner and allowed(db, user, "presale:rfq:apply"),
        solution_compare=member and allowed(db, user, "presale:solution:compare"),
        review=member and perms["review"] and bom_enabled,
        bom_enabled=bom_enabled,
        intake=owner
        and perms["intake"]
        and not ticket.project_id
        and ticket.status not in ("CLOSED", "COMPLETED", "REJECTED", "CANCELLED"),
        matches=member and perms["matches"],
        plan=owner and perms["plan"],
        price=member and perms["price"] and bom_enabled,
        contract=can_contract
        and can_cost
        and can_manage
        and (not flow or not flow.contract_id or sales_access),
        sign=can_sign and sales_access and can_cost,
        create_project=can_project and sales_access,
        handover=can_project and sales_access and not ticket.project_id,
        link_opportunity=owner and not linked and perms["opportunities"],
        backfill=owner and can_manage,
        submit_quote=owner and can_manage and perms["price"] and bom_enabled,
        project_visible=project_visible,
        pack=can_pack,
        feedback=can_feedback,
        knowledge=can_feedback and allowed(db, user, "knowledge:write"),
        knowledge_read=allowed(db, user, "knowledge:read"),
        export_cost=member and can_cost and bom_enabled,
        export_proposal=member
        and bom_enabled
        and (
            can_cost
            or (
                not owner
                and perms["review"]
                and flow is not None
                and flow.status in ("REVIEW", "ENGINEERED")
            )
        ),
    )
    return perms


def participant(db, user, ticket):
    return bool(
        user.id
        in (
            ticket.applicant_id,
            ticket.created_by,
            ticket.assignee_id,
            ticket.pm_user_id,
        )
        or user.is_superuser
        or allowed(db, user, "presale:manage")
    )


def ticket_for(db, user, ticket_id, *, assigned_approval=False):
    demand(db, user)
    ticket = (
        db.query(Ticket).filter(Ticket.id == ticket_id, tenant(Ticket, user)).first()
    )
    if not ticket or (not assigned_approval and not participant(db, user, ticket)):
        raise HTTPException(404, "未找到可访问的工单")
    return ticket


def workflow_for(db, user, ticket_id):
    return (
        db.query(Flow).filter(tenant(Flow, user), Flow.ticket_id == ticket_id).first()
    )


def owner_only(flow, user):
    if flow.owner_id != user.id:
        raise HTTPException(403, "由发起人处理，请联系工单负责人")


def opportunity_for(db, user, ticket):
    if not ticket.opportunity_id:
        raise ValueError("请先在原工单关联商机")
    opportunity = (
        db.query(Opportunity)
        .filter(tenant(Opportunity, user), Opportunity.id == ticket.opportunity_id)
        .first()
    )
    if not opportunity or not can_manage_sales_opportunity(db, user, opportunity):
        raise HTTPException(403, "商机不存在或无管理权限")
    if opportunity.stage == "LOST":
        raise ValueError("当前商机已关闭为丢单，不能继续销售流程")
    if not opportunity.customer_id or (
        ticket.customer_id and ticket.customer_id != opportunity.customer_id
    ):
        raise ValueError("工单与商机的客户不一致")
    if (
        not db.query(Customer.id)
        .filter(tenant(Customer, user), Customer.id == opportunity.customer_id)
        .first()
    ):
        raise ValueError("客户不在当前公司，请重新核对")
    return opportunity


def compact_ticket(t):
    return dict(
        id=t.id,
        number=t.ticket_no,
        title=t.title,
        customer=t.customer_name,
        customer_id=t.customer_id,
        opportunity_id=t.opportunity_id,
        project_id=t.project_id,
        assignee=t.assignee_name,
        applicant=t.applicant_name,
    )


def visible_tickets(db, user, pagination, keyword="", only_review=False):
    rights = entry_permissions(db, user)
    if not rights["tickets"] or (only_review and not rights["review"]):
        raise HTTPException(403, "当前账号不可查看该工单列表")
    q = (
        db.query(Ticket, Flow)
        .outerjoin(Flow, (Flow.ticket_id == Ticket.id) & tenant(Flow, user))
        .filter(tenant(Ticket, user))
    )
    if not user.is_superuser and not allowed(db, user, "presale:manage"):
        q = q.filter(
            or_(
                Ticket.applicant_id == user.id,
                Ticket.assignee_id == user.id,
                Ticket.created_by == user.id,
                Ticket.pm_user_id == user.id,
            )
        )
    if only_review:
        q = q.filter(Flow.status == "REVIEW", Flow.owner_id != user.id)
    q = apply_keyword_filter(
        q, Ticket, keyword, ["ticket_no", "title", "customer_name"]
    )
    total = q.count()
    page = apply_pagination(
        q.order_by(Ticket.updated_at.desc(), Ticket.id.desc()),
        pagination.offset,
        pagination.limit,
    )
    return pagination.to_response(
        [
            dict(
                **compact_ticket(t),
                status=f.status if f else "NEW",
                revision=f.revision if f else 0,
            )
            for t, f in page
        ],
        total,
    )


def operator(db, user, uid):
    row = (
        db.query(User)
        .filter(tenant(User, user), User.id == uid, User.is_active.is_(True))
        .first()
    )
    if not row:
        raise ValueError("未找到同租户在职人员")
    return row


def approval_access(db, user, kind):
    """沿用既有报价/合同或统一审批权限。调用方还必须核对当前节点的本人待办。"""
    if (
        kind not in ("QUOTE", "CONTRACT")
        or not user.is_active
        or user.tenant_id is None
    ):
        return False
    if not enabled(db, user, "project", "cost-finance"):
        return False
    prefix = kind.lower()
    if allowed(db, user, prefix + ":approve") and (
        allowed(db, user, prefix + ":read") or allowed(db, user, "cost:read")
    ):
        return True
    return all(
        allowed(db, user, c)
        for c in ("approval:approve", "approval:read", prefix + ":read")
    )


def assigned_tasks(db, user, flow):
    from app.models.approval import ApprovalInstance

    if flow.status == "QUOTE_REVIEW":
        kind, record_id, entity_id = "QUOTE", flow.quote_approval_id, flow.quote_id
    elif flow.status == "CONTRACT_REVIEW":
        kind, record_id, entity_id = (
            "CONTRACT",
            flow.contract_approval_id,
            flow.contract_id,
        )
    else:
        return []
    if not record_id or not approval_access(db, user, kind):
        return []
    return (
        db.query(ApprovalTask)
        .join(ApprovalInstance, ApprovalInstance.id == ApprovalTask.instance_id)
        .filter(
            tenant(ApprovalTask, user),
            tenant(ApprovalInstance, user),
            ApprovalTask.instance_id == record_id,
            ApprovalInstance.status == "PENDING",
            ApprovalInstance.current_node_id == ApprovalTask.node_id,
            ApprovalInstance.entity_type == kind,
            ApprovalInstance.entity_id == entity_id,
            ApprovalInstance.initiator_id != user.id,
            ApprovalTask.assignee_id == user.id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.task_type == "APPROVAL",
        )
        .all()
    )
