# -*- coding: utf-8 -*-
"""销售费用汇总、红线队列与 IPO CSV 导出。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.sales_expense_compliance import (
    SalesExpenseClaimListResponse,
    SalesExpenseSummaryResponse,
)
from app.services.sales_expense_compliance import SalesExpenseComplianceService

router = APIRouter()


def _svc(db: Session = Depends(deps.get_db)) -> SalesExpenseComplianceService:
    return SalesExpenseComplianceService(db)


@router.get(
    "/summary",
    response_model=SalesExpenseSummaryResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:read"))],
)
def get_summary(
    period: Optional[str] = Query(None, description="账期 YYYY-MM"),
    group_by: str = Query("project", description="project|customer"),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """按期间汇总销售费用结构与异常预警。"""
    if group_by not in {"project", "customer"}:
        group_by = "project"
    return svc.summary(current_user, period=period, group_by=group_by)


@router.get(
    "/redline-queue",
    response_model=SalesExpenseClaimListResponse,
    dependencies=[Depends(security.require_permission("sales_expense_compliance:read"))],
)
def redline_queue(
    period: Optional[str] = Query(None, description="账期 YYYY-MM"),
    pagination=Depends(get_pagination_query),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """红线异常预警队列。"""
    rows, total = svc.list_redline_queue(
        current_user,
        period=period,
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
    "/export/ipo-csv",
    dependencies=[
        Depends(security.require_permission("sales_expense_compliance:export"))
    ],
)
def export_ipo_csv(
    period: Optional[str] = Query(None, description="账期 YYYY-MM"),
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """导出 IPO 销售费用核查底稿 CSV。"""
    content = svc.export_ipo_csv(current_user, period=period)
    filename = f"ipo_sales_expense_{(period or 'current').replace('-', '')}.csv"
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/rules/ensure-defaults",
    dependencies=[
        Depends(security.require_permission("sales_expense_compliance:write"))
    ],
)
def ensure_default_rules(
    current_user: User = Depends(security.get_current_active_user),
    svc: SalesExpenseComplianceService = Depends(_svc),
):
    """幂等写入默认红线阈值。"""
    created = svc.ensure_default_rules(current_user)
    return {"created": created}
