# -*- coding: utf-8 -*-
"""销售费用单录入与审批端点。"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.sales_expense_compliance import (
    SalesExpenseApproveRequest,
    SalesExpenseClaimCreate,
    SalesExpenseClaimListResponse,
    SalesExpenseClaimResponse,
    SalesExpenseClaimUpdate,
    SalesExpenseSubmitRequest,
)
from app.services.sales_expense_compliance import SalesExpenseComplianceService

router = APIRouter()


def _svc(db: Session = Depends(deps.get_db)) -> SalesExpenseComplianceService:
    return SalesExpenseComplianceService(db)


@router.post(
    "/claims",
    response_model=SalesExpenseClaimResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:write"))],
)
def create_claim(
    body: SalesExpenseClaimCreate,
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """创建销售费用单（必须关联项目或客户）。"""
    return svc.create_claim(body.model_dump(), current_user)


@router.get(
    "/claims",
    response_model=SalesExpenseClaimListResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:read"))],
)
def list_claims(
    keyword: Optional[str] = Query(None),
    expense_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    has_redline: Optional[bool] = Query(None),
    project_id: Optional[int] = Query(None),
    customer_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    pagination=Depends(get_pagination_query),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """费用单列表。"""
    rows, total = svc.list_claims(
        current_user,
        keyword=keyword,
        expense_type=expense_type,
        status=status,
        has_redline=has_redline,
        project_id=project_id,
        customer_id=customer_id,
        date_from=date_from,
        date_to=date_to,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return {
        "items": rows,
        "total": total,
        "page": pagination.page,
        "page_size": pagination.page_size,
    }


@router.get(
    "/claims/{claim_id}",
    response_model=SalesExpenseClaimResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:read"))],
)
def get_claim(
    claim_id: int = Path(..., description="费用单ID"),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """费用单详情（含红线与审计日志）。"""
    return svc.get_claim(claim_id, current_user)


@router.patch(
    "/claims/{claim_id}",
    response_model=SalesExpenseClaimResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:write"))],
)
def update_claim(
    body: SalesExpenseClaimUpdate,
    claim_id: int = Path(...),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """更新草稿费用单。"""
    return svc.update_claim(
        claim_id, body.model_dump(exclude_unset=True), current_user
    )


@router.post(
    "/claims/{claim_id}/submit",
    response_model=SalesExpenseClaimResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:write"))],
)
def submit_claim(
    body: SalesExpenseSubmitRequest,
    claim_id: int = Path(...),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """提交费用单；触发红线须填例外说明并升级审批。"""
    return svc.submit_claim(claim_id, body.model_dump(), current_user)


@router.post(
    "/claims/{claim_id}/approve",
    response_model=SalesExpenseClaimResponse,
    dependencies=[
        Depends(security.require_permission("sales_expense_compliance:approve"))
    ],
)
def approve_claim(
    body: SalesExpenseApproveRequest,
    claim_id: int = Path(...),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """审批费用单（含升级审批）。"""
    return svc.approve_claim(claim_id, body.model_dump(), current_user)
