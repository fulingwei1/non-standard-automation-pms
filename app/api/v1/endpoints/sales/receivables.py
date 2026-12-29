# -*- coding: utf-8 -*-
"""
应收账款管理 API endpoints

包含：
- 应收账龄分析
- 逾期应收列表
- 应收账款汇总统计
"""

from datetime import date
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.core.sales_permissions import filter_sales_finance_data_by_scope
from app.models.sales import Contract, Invoice
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.services.sales.aging_service import (
    accumulate_aging,
    days_overdue,
    serialize_aging,
    unpaid_of,
)
from app.services.sales.ar_reconciliation import money

router = APIRouter()

RECEIVABLE_PAYMENT_STATUSES = ("PENDING", "PARTIAL", "OVERDUE")


def _apply_receivable_scope(query, current_user: User, db: Session):
    return filter_sales_finance_data_by_scope(
        query.outerjoin(Contract, Invoice.contract_id == Contract.id),
        current_user,
        db,
        Contract,
        "sales_owner_id",
    )


def _base_receivable_query(db: Session, current_user: User):
    query = db.query(Invoice).filter(
        Invoice.status == "ISSUED",
        Invoice.payment_status.in_(list(RECEIVABLE_PAYMENT_STATUSES)),
    )
    return _apply_receivable_scope(query, current_user, db)


def _serialize_receivable_item(invoice: Invoice, today: date) -> dict[str, Any]:
    contract = invoice.contract
    unpaid = unpaid_of(invoice)
    overdue = days_overdue(invoice.due_date, today)
    return {
        "id": invoice.id,
        "invoice_code": invoice.invoice_code,
        "contract_id": invoice.contract_id,
        "contract_code": contract.contract_code if contract else None,
        "customer_id": contract.customer_id if contract else None,
        "customer_name": (
            contract.customer.customer_name if contract and contract.customer else None
        ),
        "invoice_amount": float(money(invoice.total_amount or invoice.amount or 0)),
        "paid_amount": float(money(invoice.paid_amount or 0)),
        "unpaid_amount": float(unpaid),
        "due_date": invoice.due_date,
        "overdue_days": max(0, overdue or 0),
        "payment_status": invoice.payment_status,
        "issue_date": invoice.issue_date,
        "remark": invoice.remark,
    }


@router.get("/receivables", response_model=PaginatedResponse)
def get_receivables_list(
    *,
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    customer_id: Optional[int] = Query(None, description="客户 ID 筛选"),
    contract_id: Optional[int] = Query(None, description="合同 ID 筛选"),
    payment_status: Optional[str] = Query(None, description="收款状态筛选"),
    current_user: User = Depends(security.require_permission("contract:read")),
) -> Any:
    """应收账款列表（已集成数据权限过滤）"""
    today = date.today()
    query = _base_receivable_query(db, current_user)

    if customer_id:
        query = query.filter(Contract.customer_id == customer_id)
    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)
    if payment_status:
        query = query.filter(Invoice.payment_status == payment_status)

    total = query.count()
    invoices = apply_pagination(
        query.order_by(Invoice.due_date.desc()), pagination.offset, pagination.limit
    ).all()
    items = [_serialize_receivable_item(inv, today) for inv in invoices]

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.get("/receivables/aging", response_model=ResponseModel)
def get_receivables_aging(
    *,
    db: Session = Depends(deps.get_db),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    contract_id: Optional[int] = Query(None, description="合同ID筛选"),
    current_user: User = Depends(security.require_permission("contract:read")),
) -> Any:
    """
    应收账龄分析

    分段：not_due / 0-30 / 31-90 / 91-180 / 181-365 / over_1y
    空到期日计入 not_due，且纳入 total_unpaid。
    """
    query = _base_receivable_query(db, current_user)
    if customer_id:
        query = query.filter(Contract.customer_id == customer_id)
    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)

    result = accumulate_aging(query.all(), today=date.today())
    return ResponseModel(code=200, message="success", data=serialize_aging(result))


@router.get("/receivables/overdue", response_model=PaginatedResponse)
def get_overdue_receivables(
    *,
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    contract_id: Optional[int] = Query(None, description="合同ID筛选"),
    min_overdue_days: Optional[int] = Query(None, description="最小逾期天数"),
    current_user: User = Depends(security.require_permission("contract:read")),
) -> Any:
    """逾期应收列表（min_overdue_days 在分页前过滤）"""
    today = date.today()
    query = db.query(Invoice).filter(
        Invoice.status == "ISSUED",
        Invoice.payment_status.in_(list(RECEIVABLE_PAYMENT_STATUSES)),
        Invoice.due_date.isnot(None),
        Invoice.due_date < today,
    )
    query = _apply_receivable_scope(query, current_user, db)

    if customer_id:
        query = query.filter(Contract.customer_id == customer_id)
    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)

    # 先取候选再按最小逾期天数过滤，保证 total 准确
    candidates = query.order_by(Invoice.due_date).all()
    filtered = []
    for invoice in candidates:
        overdue = days_overdue(invoice.due_date, today) or 0
        if unpaid_of(invoice) <= 0:
            continue
        if min_overdue_days is not None and overdue < min_overdue_days:
            continue
        filtered.append(invoice)

    total = len(filtered)
    page_items = filtered[pagination.offset : pagination.offset + pagination.limit]
    items = [_serialize_receivable_item(inv, today) for inv in page_items]

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.get("/receivables/summary", response_model=ResponseModel)
def get_receivables_summary(
    *,
    db: Session = Depends(deps.get_db),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    contract_id: Optional[int] = Query(None, description="合同ID筛选"),
    current_user: User = Depends(security.require_permission("contract:read")),
) -> Any:
    """应收账款统计（已集成数据权限过滤）"""
    query = db.query(Invoice).filter(Invoice.status == "ISSUED")
    query = _apply_receivable_scope(query, current_user, db)

    if customer_id:
        query = query.filter(Contract.customer_id == customer_id)
    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)

    invoices = query.all()
    today = date.today()

    total_amount = Decimal("0.00")
    paid_amount = Decimal("0.00")
    unpaid_amount = Decimal("0.00")
    partial_amount = Decimal("0.00")
    overdue_amount = Decimal("0.00")
    overdue_count = 0

    for invoice in invoices:
        total = money(invoice.total_amount or invoice.amount or 0)
        paid = money(invoice.paid_amount or 0)
        unpaid = money(total - paid)
        total_amount = money(total_amount + total)
        paid_amount = money(paid_amount + paid)
        unpaid_amount = money(unpaid_amount + unpaid)

        if invoice.payment_status == "PARTIAL":
            partial_amount = money(partial_amount + unpaid)

        if (
            invoice.due_date
            and invoice.due_date < today
            and invoice.payment_status in RECEIVABLE_PAYMENT_STATUSES
            and unpaid > 0
        ):
            overdue_amount = money(overdue_amount + unpaid)
            overdue_count += 1

    collection_rate = (
        money(paid_amount / total_amount * 100) if total_amount > 0 else Decimal("0.00")
    )

    return ResponseModel(
        code=200,
        message="success",
        data={
            "total_amount": float(total_amount),
            "paid_amount": float(paid_amount),
            "unpaid_amount": float(unpaid_amount),
            "partial_amount": float(partial_amount),
            "overdue_amount": float(overdue_amount),
            "overdue_count": overdue_count,
            "collection_rate": float(collection_rate),
            "invoice_count": len(invoices),
            "paid_count": len([inv for inv in invoices if inv.payment_status == "PAID"]),
            "partial_count": len(
                [inv for inv in invoices if inv.payment_status == "PARTIAL"]
            ),
            "pending_count": len(
                [inv for inv in invoices if inv.payment_status == "PENDING"]
            ),
        },
    )
