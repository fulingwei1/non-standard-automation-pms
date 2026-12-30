# -*- coding: utf-8 -*-
"""
客户关联数据查询
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.core.sales_permissions import check_sales_data_permission
from app.models.project import Customer, Project
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.project import ProjectListResponse
from app.utils.db_helpers import get_or_404

router = APIRouter()


@router.get("/{customer_id}/projects", response_model=PaginatedResponse[ProjectListResponse])
def get_customer_projects(
    *,
    db: Session = Depends(deps.get_db),
    customer_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    current_user: User = Depends(security.require_permission("customer:read")),
) -> Any:
    """
    获取客户的项目列表
    """
    customer = get_or_404(db, Customer, customer_id, "客户不存在")

    # 数据权限：校验当前用户是否有权访问该客户
    if not check_sales_data_permission(customer, current_user, db, "sales_owner_id"):
        raise HTTPException(status_code=403, detail="无权访问该客户的项目列表")

    query = db.query(Project).filter(Project.customer_id == customer_id)
    total = query.count()
    projects = apply_pagination(
        query.order_by(desc(Project.created_at)), pagination.offset, pagination.limit
    ).all()

    items = [
        ProjectListResponse(
            id=project.id,
            project_code=project.project_code,
            project_name=project.project_name,
            customer_name=project.customer_name,
            stage=project.stage,
            health=project.health,
            progress_pct=project.progress_pct,
            budget_amount=project.budget_amount,
            pm_name=project.pm_name,
            pm_id=project.pm_id,
            sales_id=project.salesperson_id,
            te_id=getattr(project, "te_id", None),
            contract_id=project.contract_id,
            opportunity_id=project.opportunity_id,
        )
        for project in projects
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )
