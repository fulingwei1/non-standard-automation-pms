# -*- coding: utf-8 -*-
"""
商务支持模块 - 客户对账单 API endpoints
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter
from app.core import security
from app.models.business_support import Reconciliation
from app.models.project import Customer, Project
from app.models.project.financial import ProjectPaymentPlan
from app.models.sales import Contract
from app.models.user import User
from app.schemas.business_support import (
    ReconciliationCreate,
    ReconciliationResponse,
    ReconciliationUpdate,
)
from app.schemas.common import PaginatedResponse, ResponseModel
from app.services.sales.ar_reconciliation import money
from app.utils.db_helpers import get_or_404

from .utils import _send_department_notification, generate_reconciliation_no

router = APIRouter()


def _tenant_id(current_user: User) -> Optional[int]:
    return getattr(current_user, "tenant_id", None)


def _customer_project_ids(db: Session, customer_id: int, tenant_id: Optional[int]):
    query = db.query(Project.id).filter(Project.customer_id == customer_id)
    if tenant_id is not None and hasattr(Project, "tenant_id"):
        query = query.filter(
            (Project.tenant_id == tenant_id) | (Project.tenant_id.is_(None))
        )
    return [row[0] for row in query.all()]


def _calc_opening_balance(
    db: Session, project_ids: list[int], period_start: date, tenant_id: Optional[int]
) -> Decimal:
    if not project_ids:
        return money(0)
    query = db.query(
        func.coalesce(
            func.sum(ProjectPaymentPlan.planned_amount - ProjectPaymentPlan.actual_amount),
            0,
        )
    ).filter(
        ProjectPaymentPlan.project_id.in_(project_ids),
        ProjectPaymentPlan.planned_date < period_start,
        ProjectPaymentPlan.status.in_(["PENDING", "PARTIAL", "INVOICED"]),
    )
    if tenant_id is not None:
        query = query.filter(
            (ProjectPaymentPlan.tenant_id == tenant_id)
            | (ProjectPaymentPlan.tenant_id.is_(None))
        )
    return money(query.scalar() or 0)


def _calc_period_sales(
    db: Session, customer_id: int, period_start: date, period_end: date, tenant_id: Optional[int]
) -> Decimal:
    # 使用 signing_date（模型字段），不再用错误的 signed_date
    query = db.query(func.coalesce(func.sum(Contract.total_amount), 0)).filter(
        Contract.customer_id == customer_id,
        Contract.signing_date >= period_start,
        Contract.signing_date <= period_end,
        Contract.status.in_(["SIGNED", "ACTIVE", "EXECUTING", "COMPLETED"]),
    )
    if tenant_id is not None:
        query = query.filter(
            (Contract.tenant_id == tenant_id) | (Contract.tenant_id.is_(None))
        )
    return money(query.scalar() or 0)


def _calc_period_receipt(
    db: Session, project_ids: list[int], period_start: date, period_end: date, tenant_id: Optional[int]
) -> Decimal:
    if not project_ids:
        return money(0)
    # 按实际回款日 actual_date，而非 planned_date
    query = db.query(func.coalesce(func.sum(ProjectPaymentPlan.actual_amount), 0)).filter(
        ProjectPaymentPlan.project_id.in_(project_ids),
        ProjectPaymentPlan.actual_date >= period_start,
        ProjectPaymentPlan.actual_date <= period_end,
        ProjectPaymentPlan.actual_amount > 0,
    )
    if tenant_id is not None:
        query = query.filter(
            (ProjectPaymentPlan.tenant_id == tenant_id)
            | (ProjectPaymentPlan.tenant_id.is_(None))
        )
    return money(query.scalar() or 0)


# ==================== 客户对账单 ====================


@router.post(
    "/reconciliations",
    response_model=ResponseModel[ReconciliationResponse],
    summary="生成客户对账单",
)
def create_reconciliation(
    reconciliation_data: ReconciliationCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("finance:create")),
):
    """生成客户对账单（ORM + tenant_id 隔离，禁止裸 SQL 跨租户）"""
    try:
        # 检查客户是否存在
        customer = db.query(Customer).filter(Customer.id == reconciliation_data.customer_id).first()
        if not customer:
            raise HTTPException(status_code=404, detail="客户不存在")

        tenant_id = _tenant_id(current_user)
        project_ids = _customer_project_ids(db, reconciliation_data.customer_id, tenant_id)

        opening_balance = _calc_opening_balance(
            db, project_ids, reconciliation_data.period_start, tenant_id
        )
        period_sales = _calc_period_sales(
            db,
            reconciliation_data.customer_id,
            reconciliation_data.period_start,
            reconciliation_data.period_end,
            tenant_id,
        )
        period_receipt = _calc_period_receipt(
            db,
            project_ids,
            reconciliation_data.period_start,
            reconciliation_data.period_end,
            tenant_id,
        )
        closing_balance = money(opening_balance + period_sales - period_receipt)

        # 生成对账单号
        reconciliation_no = generate_reconciliation_no(db)

        # 创建对账单
        reconciliation = Reconciliation(
            reconciliation_no=reconciliation_no,
            customer_id=reconciliation_data.customer_id,
            customer_name=customer.customer_name,
            period_start=reconciliation_data.period_start,
            period_end=reconciliation_data.period_end,
            opening_balance=opening_balance,
            period_sales=period_sales,
            period_receipt=period_receipt,
            closing_balance=closing_balance,
            status="draft",
            remark=reconciliation_data.remark,
        )

        db.add(reconciliation)
        db.commit()
        db.refresh(reconciliation)

        return ResponseModel(
            code=200,
            message="生成客户对账单成功",
            data=ReconciliationResponse(
                id=reconciliation.id,
                reconciliation_no=reconciliation.reconciliation_no,
                customer_id=reconciliation.customer_id,
                customer_name=reconciliation.customer_name,
                period_start=reconciliation.period_start,
                period_end=reconciliation.period_end,
                opening_balance=reconciliation.opening_balance,
                period_sales=reconciliation.period_sales,
                period_receipt=reconciliation.period_receipt,
                closing_balance=reconciliation.closing_balance,
                status=reconciliation.status,
                sent_date=reconciliation.sent_date,
                confirm_date=reconciliation.confirm_date,
                customer_confirmed=reconciliation.customer_confirmed,
                customer_confirm_date=reconciliation.customer_confirm_date,
                customer_difference=reconciliation.customer_difference,
                difference_reason=reconciliation.difference_reason,
                reconciliation_file_id=reconciliation.reconciliation_file_id,
                confirmed_file_id=reconciliation.confirmed_file_id,
                remark=reconciliation.remark,
                created_at=reconciliation.created_at,
                updated_at=reconciliation.updated_at,
            ),
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"生成客户对账单失败: {str(e)}")


@router.get(
    "/reconciliations",
    response_model=ResponseModel[PaginatedResponse[ReconciliationResponse]],
    summary="获取客户对账单列表",
)
def get_reconciliations(
    pagination: PaginationParams = Depends(get_pagination_query),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    reconciliation_status: Optional[str] = Query(None, alias="status", description="状态筛选"),
    search: Optional[str] = Query(None, description="搜索关键词"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """获取客户对账单列表"""
    try:
        query = db.query(Reconciliation)

        # 筛选条件
        if customer_id:
            query = query.filter(Reconciliation.customer_id == customer_id)
        if reconciliation_status:
            query = query.filter(Reconciliation.status == reconciliation_status)

        # 应用关键词过滤（对账单号/客户名称）
        query = apply_keyword_filter(
            query, Reconciliation, search, ["reconciliation_no", "customer_name"]
        )

        # 总数
        total = query.count()

        # 分页
        items = (
            query.order_by(desc(Reconciliation.created_at))
            .offset(pagination.offset)
            .limit(pagination.limit)
            .all()
        )

        # 转换为响应格式
        reconciliation_list = [
            ReconciliationResponse(
                id=item.id,
                reconciliation_no=item.reconciliation_no,
                customer_id=item.customer_id,
                customer_name=item.customer_name,
                period_start=item.period_start,
                period_end=item.period_end,
                opening_balance=item.opening_balance,
                period_sales=item.period_sales,
                period_receipt=item.period_receipt,
                closing_balance=item.closing_balance,
                status=item.status,
                sent_date=item.sent_date,
                confirm_date=item.confirm_date,
                customer_confirmed=item.customer_confirmed,
                customer_confirm_date=item.customer_confirm_date,
                customer_difference=item.customer_difference,
                difference_reason=item.difference_reason,
                reconciliation_file_id=item.reconciliation_file_id,
                confirmed_file_id=item.confirmed_file_id,
                remark=item.remark,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            for item in items
        ]

        return ResponseModel(
            code=200,
            message="获取客户对账单列表成功",
            data=PaginatedResponse(
                items=reconciliation_list,
                total=total,
                page=pagination.page,
                page_size=pagination.page_size,
                pages=pagination.pages_for_total(total),
            ),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取客户对账单列表失败: {str(e)}")


@router.get(
    "/reconciliations/{reconciliation_id}",
    response_model=ResponseModel[ReconciliationResponse],
    summary="获取客户对账单详情",
)
def get_reconciliation(
    reconciliation_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """获取客户对账单详情"""
    try:
        reconciliation = get_or_404(db, Reconciliation, reconciliation_id, "客户对账单不存在")

        return ResponseModel(
            code=200,
            message="获取客户对账单详情成功",
            data=ReconciliationResponse(
                id=reconciliation.id,
                reconciliation_no=reconciliation.reconciliation_no,
                customer_id=reconciliation.customer_id,
                customer_name=reconciliation.customer_name,
                period_start=reconciliation.period_start,
                period_end=reconciliation.period_end,
                opening_balance=reconciliation.opening_balance,
                period_sales=reconciliation.period_sales,
                period_receipt=reconciliation.period_receipt,
                closing_balance=reconciliation.closing_balance,
                status=reconciliation.status,
                sent_date=reconciliation.sent_date,
                confirm_date=reconciliation.confirm_date,
                customer_confirmed=reconciliation.customer_confirmed,
                customer_confirm_date=reconciliation.customer_confirm_date,
                customer_difference=reconciliation.customer_difference,
                difference_reason=reconciliation.difference_reason,
                reconciliation_file_id=reconciliation.reconciliation_file_id,
                confirmed_file_id=reconciliation.confirmed_file_id,
                remark=reconciliation.remark,
                created_at=reconciliation.created_at,
                updated_at=reconciliation.updated_at,
            ),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取客户对账单详情失败: {str(e)}")


@router.put(
    "/reconciliations/{reconciliation_id}",
    response_model=ResponseModel[ReconciliationResponse],
    summary="更新客户对账单",
)
def update_reconciliation(
    reconciliation_id: int,
    reconciliation_data: ReconciliationUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """更新客户对账单"""
    try:
        reconciliation = get_or_404(db, Reconciliation, reconciliation_id, "客户对账单不存在")

        # 更新字段
        update_data = reconciliation_data.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(reconciliation, key, value)

        # 如果客户确认，更新确认日期
        if reconciliation_data.customer_confirmed and not reconciliation.customer_confirm_date:
            reconciliation.customer_confirm_date = date.today()
            reconciliation.status = "confirmed"

        db.commit()
        db.refresh(reconciliation)

        return ResponseModel(
            code=200,
            message="更新客户对账单成功",
            data=ReconciliationResponse(
                id=reconciliation.id,
                reconciliation_no=reconciliation.reconciliation_no,
                customer_id=reconciliation.customer_id,
                customer_name=reconciliation.customer_name,
                period_start=reconciliation.period_start,
                period_end=reconciliation.period_end,
                opening_balance=reconciliation.opening_balance,
                period_sales=reconciliation.period_sales,
                period_receipt=reconciliation.period_receipt,
                closing_balance=reconciliation.closing_balance,
                status=reconciliation.status,
                sent_date=reconciliation.sent_date,
                confirm_date=reconciliation.confirm_date,
                customer_confirmed=reconciliation.customer_confirmed,
                customer_confirm_date=reconciliation.customer_confirm_date,
                customer_difference=reconciliation.customer_difference,
                difference_reason=reconciliation.difference_reason,
                reconciliation_file_id=reconciliation.reconciliation_file_id,
                confirmed_file_id=reconciliation.confirmed_file_id,
                remark=reconciliation.remark,
                created_at=reconciliation.created_at,
                updated_at=reconciliation.updated_at,
            ),
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"更新客户对账单失败: {str(e)}")


@router.post(
    "/reconciliations/{reconciliation_id}/send", response_model=ResponseModel, summary="发送对账单"
)
def send_reconciliation(
    reconciliation_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """发送对账单给客户"""
    try:
        reconciliation = get_or_404(db, Reconciliation, reconciliation_id, "客户对账单不存在")

        if reconciliation.status != "draft":
            raise HTTPException(status_code=400, detail="对账单已发送，无法重复发送")

        # 更新状态
        reconciliation.status = "sent"
        reconciliation.sent_date = date.today()

        db.commit()

        # 实际发送对账单通知（邮件、系统消息等）
        # 查找财务部门和销售部门的相关人员发送通知

        # 查找财务部门用户
        finance_query = db.query(User).filter(User.is_active)
        finance_query = apply_keyword_filter(
            finance_query,
            User,
            "财务",
            "department",
            use_ilike=False,
        )
        finance_users = finance_query.all()

        # 查找销售部门用户
        sales_query = db.query(User).filter(User.is_active)
        sales_query = apply_keyword_filter(
            sales_query,
            User,
            "销售",
            "department",
            use_ilike=False,
        )
        sales_users = sales_query.all()

        # 合并去重
        notified_user_ids = set()
        for user in finance_users + sales_users:
            notified_user_ids.add(user.id)

        # 发送系统通知
        notification_title = f"客户对账单已发送 - {reconciliation.customer_name}"
        notification_content = (
            f"对账单号: {reconciliation.reconciliation_no}\n"
            f"客户名称: {reconciliation.customer_name}\n"
            f"对账期间: {reconciliation.period_start} 至 {reconciliation.period_end}\n"
            f"本期销售额: {float(reconciliation.period_sales):,.2f} 元\n"
            f"本期回款: {float(reconciliation.period_receipt):,.2f} 元\n"
            f"期末应收余额: {float(reconciliation.closing_balance):,.2f} 元\n"
            f"发送日期: {reconciliation.sent_date}"
        )

        for user_id in notified_user_ids:
            _send_department_notification(
                db=db,
                user_id=user_id,
                notification_type="RECONCILIATION_SENT",
                title=notification_title,
                content=notification_content,
                source_type="RECONCILIATION",
                source_id=reconciliation.id,
                priority="NORMAL",
                extra_data={
                    "reconciliation_no": reconciliation.reconciliation_no,
                    "customer_id": reconciliation.customer_id,
                    "customer_name": reconciliation.customer_name,
                    "period_start": str(reconciliation.period_start),
                    "period_end": str(reconciliation.period_end),
                    "closing_balance": float(reconciliation.closing_balance),
                },
            )

        return ResponseModel(
            code=200, message=f"发送对账单成功，已通知 {len(notified_user_ids)} 位相关人员"
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"发送对账单失败: {str(e)}")
