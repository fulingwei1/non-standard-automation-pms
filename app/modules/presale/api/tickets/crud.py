# -*- coding: utf-8 -*-
"""
售前工单管理 - CRUD操作
"""
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.core.sales_permissions import can_manage_sales_opportunity
from app.modules.presale.models import PresaleSupportTicket
from app.models.sales import Lead, Opportunity
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.presale import TicketCreate, TicketResponse, TicketUpdate
from app.utils.db_helpers import get_or_404, save_obj

from .utils import build_ticket_response, expand_ticket_status_filter, generate_ticket_no

router = APIRouter()


@router.get("", response_model=PaginatedResponse)
def read_tickets(
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None, description="关键词搜索（工单编号/标题）"),
    status: Optional[str] = Query(None, description="状态筛选"),
    ticket_type: Optional[str] = Query(None, description="工单类型筛选"),
    ticket_id: Optional[int] = Query(None, description="工单ID筛选"),
    lead_id: Optional[int] = Query(None, description="线索ID筛选"),
    opportunity_id: Optional[int] = Query(None, description="商机ID筛选"),
    project_id: Optional[int] = Query(None, description="项目ID筛选"),
    applicant_id: Optional[int] = Query(None, description="申请人ID筛选"),
    assignee_id: Optional[int] = Query(None, description="处理人ID筛选"),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    工单列表
    """
    query = db.query(PresaleSupportTicket)

    query = apply_keyword_filter(query, PresaleSupportTicket, keyword, ["ticket_no", "title"])

    if status:
        expanded_status_values: list[str] = []
        if "," in status:
            status_values = [item.strip() for item in status.split(",") if item.strip()]
        else:
            status_values = [status]
        for status_value in status_values:
            expanded_status_values.extend(expand_ticket_status_filter(status_value))
        if expanded_status_values:
            query = query.filter(PresaleSupportTicket.status.in_(sorted(set(expanded_status_values))))

    if ticket_type:
        if "," in ticket_type:
            ticket_type_values = [item.strip() for item in ticket_type.split(",") if item.strip()]
            if ticket_type_values:
                query = query.filter(PresaleSupportTicket.ticket_type.in_(ticket_type_values))
        else:
            query = query.filter(PresaleSupportTicket.ticket_type == ticket_type)

    if ticket_id:
        query = query.filter(PresaleSupportTicket.id == ticket_id)

    if lead_id:
        query = query.filter(PresaleSupportTicket.lead_id == lead_id)

    if opportunity_id:
        query = query.filter(PresaleSupportTicket.opportunity_id == opportunity_id)

    if project_id:
        query = query.filter(PresaleSupportTicket.project_id == project_id)

    if applicant_id:
        query = query.filter(PresaleSupportTicket.applicant_id == applicant_id)

    if assignee_id:
        query = query.filter(PresaleSupportTicket.assignee_id == assignee_id)

    if customer_id:
        query = query.filter(PresaleSupportTicket.customer_id == customer_id)

    total = query.count()
    tickets = apply_pagination(
        query.order_by(desc(PresaleSupportTicket.created_at)), pagination.offset, pagination.limit
    ).all()

    opportunity_ids = {
        ticket.opportunity_id for ticket in tickets if ticket.opportunity_id is not None
    }
    opportunities_by_id = {}
    if opportunity_ids:
        opportunities = db.query(Opportunity).filter(Opportunity.id.in_(opportunity_ids)).all()
        opportunities_by_id = {opportunity.id: opportunity for opportunity in opportunities}

    items = [
        build_ticket_response(ticket, opportunities_by_id.get(ticket.opportunity_id))
        for ticket in tickets
    ]

    return pagination.to_response(items, total)


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    *,
    db: Session = Depends(deps.get_db),
    ticket_in: TicketCreate,
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    创建支持申请（已集成PM介入策略判断）
    """
    import logging
    from datetime import datetime

    from app.modules.presale.services.pm_involvement_service import PMInvolvementService

    logger = logging.getLogger(__name__)

    opportunity = None
    if ticket_in.opportunity_id:
        opportunity = (
            db.query(Opportunity)
            .filter(Opportunity.id == ticket_in.opportunity_id)
            .first()
        )

    lead = None
    if ticket_in.lead_id:
        lead = db.query(Lead).filter(Lead.id == ticket_in.lead_id).first()
        if not lead:
            raise HTTPException(status_code=404, detail="线索不存在")
    elif opportunity and opportunity.lead_id:
        lead = db.query(Lead).filter(Lead.id == opportunity.lead_id).first()

    if ticket_in.ticket_type == "SOLUTION_REVIEW":
        if not opportunity:
            raise HTTPException(status_code=400, detail="方案评审必须关联商机")
        gate_status = (opportunity.gate_status or "").upper()
        if gate_status not in {"PASS", "PASSED"}:
            raise HTTPException(status_code=400, detail="商机阶段门未通过，无法申请评审")
        if not can_manage_sales_opportunity(db, current_user, opportunity):
            raise HTTPException(status_code=403, detail="无权限为该商机申请评审")

    ticket_status = "PENDING"
    resolved_customer_name = (
        ticket_in.customer_name
        or (
            opportunity.customer.customer_name
            if opportunity and getattr(opportunity, "customer", None)
            else None
        )
        or (lead.customer_name if lead else None)
    )
    resolved_lead_id = ticket_in.lead_id or (opportunity.lead_id if opportunity else None)

    # 创建工单基本信息
    ticket = PresaleSupportTicket(
        tenant_id=current_user.tenant_id,
        ticket_no=generate_ticket_no(db),
        title=ticket_in.title,
        ticket_type=ticket_in.ticket_type,
        urgency=ticket_in.urgency,
        description=ticket_in.description or (lead.demand_summary if lead else None),
        customer_id=ticket_in.customer_id or (opportunity.customer_id if opportunity else None),
        customer_name=resolved_customer_name,
        lead_id=resolved_lead_id,
        opportunity_id=ticket_in.opportunity_id,
        project_id=ticket_in.project_id,
        applicant_id=current_user.id,
        applicant_name=current_user.real_name or current_user.username,
        applicant_dept=current_user.department,
        apply_time=datetime.now(),
        expected_date=ticket_in.expected_date,
        deadline=ticket_in.deadline,
        status=ticket_status,
        created_by=current_user.id,
    )

    # ========================================
    # PM介入策略判断（2026-02-15新增）
    # ========================================
    try:
        project_type = (
            getattr(opportunity, "project_type", None)
            or getattr(opportunity, "equipment_type", None)
            or ticket_in.title
            or ""
        )
        industry = (getattr(ticket_in, "industry", None) or (lead.industry if lead else "") or "")
        similar_projects = PMInvolvementService.get_similar_project_count(
            project_type, industry, db
        )
        has_standard_solution = bool(
            getattr(ticket_in, "has_standard_solution", False)
        ) or PMInvolvementService.check_has_standard_solution(project_type, industry, db)

        # 准备项目数据（从工单信息中提取）
        project_data = {
            "项目金额": getattr(ticket_in, "estimated_amount", 0),
            "项目类型": project_type,
            "行业": industry,
            "是否首次做": getattr(ticket_in, "is_first_time", False),
            "历史相似项目数": similar_projects["总数"],
            "失败项目数": similar_projects["失败数"],
            "是否有标准方案": has_standard_solution,
            "技术创新点": getattr(ticket_in, "innovation_points", []),
        }

        # 调用PM介入判断服务
        pm_result = PMInvolvementService.judge_pm_involvement_timing(project_data)

        # 保存判断结果到工单
        ticket.pm_involvement_required = pm_result.get("需要PM审核", False)
        ticket.pm_involvement_risk_level = pm_result.get("风险等级", "低")
        ticket.pm_involvement_risk_factors = pm_result.get("原因", [])
        ticket.pm_involvement_checked_at = datetime.now()

        # 如果需要PM提前介入，记录日志并发送通知
        if ticket.pm_involvement_required:
            logger.warning(
                f"工单 {ticket.ticket_no} 需要PM提前介入！"
                f"风险等级: {ticket.pm_involvement_risk_level}, "
                f"风险因素数: {pm_result.get('风险因素数', 0)}"
            )

            # 发送通知给PMO（企业微信/钉钉）
            try:
                PMInvolvementService.generate_notification_message(
                    pm_result,
                    {
                        "项目名称": ticket.title,
                        "客户名称": ticket.customer_name or "未知",
                        "预估金额": project_data.get("项目金额", 0),
                    },
                )
                # TODO: 调用企业微信/钉钉通知接口
                # send_wechat_notification(notification_message)
                logger.info(f"PM介入通知已生成（待集成通知渠道）")
            except Exception as e:
                logger.error(f"发送PM介入通知失败: {e}")

    except Exception as e:
        # PM介入判断失败不影响工单创建
        logger.error(f"PM介入策略判断失败: {e}", exc_info=True)
        ticket.pm_involvement_required = False
        ticket.pm_involvement_risk_level = "低"

    # 保存工单
    save_obj(db, ticket)

    return build_ticket_response(ticket, opportunity)


@router.get("/{ticket_id}", response_model=TicketResponse)
def read_ticket(
    *,
    db: Session = Depends(deps.get_db),
    ticket_id: int,
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    工单详情
    """
    ticket = get_or_404(db, PresaleSupportTicket, ticket_id, detail="工单不存在")

    opportunity = None
    if ticket.opportunity_id:
        opportunity = db.query(Opportunity).filter(Opportunity.id == ticket.opportunity_id).first()

    return build_ticket_response(ticket, opportunity)


@router.put("/{ticket_id}", response_model=TicketResponse)
def update_ticket(
    *,
    db: Session = Depends(deps.get_db),
    ticket_id: int,
    ticket_in: TicketUpdate,
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    更新工单基础信息

    兼容前端对工单优先级/描述等字段的直接更新。
    """
    ticket = get_or_404(db, PresaleSupportTicket, ticket_id, detail="工单不存在")

    update_data = ticket_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(ticket, field, value)

    save_obj(db, ticket)

    return read_ticket(db=db, ticket_id=ticket_id, current_user=current_user)
