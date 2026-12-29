# -*- coding: utf-8 -*-
"""
回款记录管理 endpoints
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.sales import Contract, Invoice
from app.models.sales.operation_log import SalesOperationType
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.services.sales.ar_reconciliation import (
    ArValidationError,
    apply_payment_to_invoice,
    clear_invoice_payment,
    ensure_not_already_paid,
    invoice_paid as _invoice_paid,
    invoice_total as _invoice_total,
    invoice_unpaid as _invoice_unpaid,
    money,
    sync_contract_from_invoices,
    sync_payment_plan_from_invoice,
)
from app.services.sales.invoice_operation_audit import (
    invoice_audit_value as _invoice_audit_value,
    log_invoice_operation,
)


class PaymentRecordCreate(BaseModel):
    """创建付款记录请求"""

    contract_id: int = Field(..., description="合同 ID")
    payment_date: date = Field(..., description="付款日期")
    amount: Decimal = Field(..., gt=0, description="付款金额")
    payment_method: Optional[str] = Field(default=None, description="付款方式")
    transaction_no: Optional[str] = Field(default=None, description="交易号")
    remarks: Optional[str] = Field(default=None, description="备注")


class PaymentRecordUpdate(BaseModel):
    """更新付款记录请求"""

    payment_date: Optional[date] = Field(default=None, description="付款日期")
    amount: Optional[Decimal] = Field(default=None, ge=0, description="已收款金额")
    payment_status: Optional[str] = Field(default=None, description="收款状态")
    payment_method: Optional[str] = Field(default=None, description="付款方式")
    transaction_no: Optional[str] = Field(default=None, description="交易号")
    remarks: Optional[str] = Field(default=None, description="备注")


router = APIRouter()


def _apply_invoice_scope(query, current_user: User, db: Session):
    return security.filter_sales_finance_data_by_scope(
        query.outerjoin(Contract, Invoice.contract_id == Contract.id),
        current_user,
        db,
        Contract,
        "sales_owner_id",
    )


def _get_scoped_invoice(db: Session, invoice_id: int, current_user: User) -> Invoice:
    invoice = _apply_invoice_scope(
        db.query(Invoice).filter(Invoice.id == invoice_id),
        current_user,
        db,
    ).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="发票不存在或无权访问")
    return invoice


def _log_invoice_payment_operation(
    db: Session,
    invoice: Invoice,
    operation_type: str,
    operator: User,
    old_value: dict[str, Any],
    new_value: dict[str, Any],
    operation_desc: str,
    remark: str | None = None,
) -> None:
    log_invoice_operation(
        db,
        invoice,
        operation_type=operation_type,
        operator=operator,
        old_value=old_value,
        new_value=new_value,
        operation_desc=operation_desc,
        remark=remark,
    )


@router.get("/payments/overdue", response_model=PaginatedResponse)
def get_overdue_payments(
    *,
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    获取逾期付款列表
    """
    today = date.today()

    query = db.query(Invoice).filter(
        Invoice.status == "ISSUED",
        Invoice.payment_status.in_(["PENDING", "PARTIAL"]),
        Invoice.due_date.isnot(None),
        Invoice.due_date < today,
    )

    # Issue 7.1: 应用财务数据权限过滤
    query = _apply_invoice_scope(query, current_user, db)

    total = query.count()
    invoices = apply_pagination(
        query.order_by(desc(Invoice.due_date)), pagination.offset, pagination.limit
    ).all()

    items = []
    for invoice in invoices:
        contract = invoice.contract
        total_amount = invoice.total_amount or invoice.amount or Decimal("0")
        paid = invoice.paid_amount or Decimal("0")
        unpaid = total_amount - paid
        overdue_days = (today - invoice.due_date).days

        items.append(
            {
                "id": invoice.id,
                "invoice_code": invoice.invoice_code,
                "contract_id": invoice.contract_id,
                "contract_code": contract.contract_code if contract else None,
                "project_id": invoice.project_id,
                "project_code": invoice.project.project_code if invoice.project else None,
                "customer_id": contract.customer_id if contract else None,
                "customer_name": (
                    contract.customer.customer_name if contract and contract.customer else None
                ),
                "invoice_amount": float(total_amount),
                "paid_amount": float(paid),
                "unpaid_amount": float(unpaid),
                "payment_status": invoice.payment_status,
                "due_date": invoice.due_date,
                "overdue_days": overdue_days,
            }
        )

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.get("/payments/reconciliation", response_model=ResponseModel)
def get_payment_reconciliation(
    *,
    db: Session = Depends(deps.get_db),
    contract_id: Optional[int] = Query(None, description="合同 ID 筛选"),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    获取付款对账数据（按合同汇总已开票、已收款、未收款）
    """
    query = db.query(Invoice).filter(Invoice.status == "ISSUED")

    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)

    # Issue 7.1: 应用财务数据权限过滤
    query = _apply_invoice_scope(query, current_user, db)

    invoices = query.all()

    # 按合同汇总
    contract_data = {}
    for invoice in invoices:
        cid = invoice.contract_id
        if cid not in contract_data:
            contract = invoice.contract
            contract_data[cid] = {
                "contract_id": cid,
                "contract_code": contract.contract_code if contract else None,
                "customer_id": contract.customer_id if contract else None,
                "customer_name": (
                    contract.customer.customer_name if contract and contract.customer else None
                ),
                "total_invoiced": Decimal("0"),
                "total_paid": Decimal("0"),
                "invoices": [],
            }
        total = invoice.total_amount or invoice.amount or Decimal("0")
        paid = invoice.paid_amount or Decimal("0")
        contract_data[cid]["total_invoiced"] += total
        contract_data[cid]["total_paid"] += paid
        contract_data[cid]["invoices"].append(
            {
                "invoice_id": invoice.id,
                "invoice_code": invoice.invoice_code,
                "amount": float(total),
                "paid_amount": float(paid),
                "payment_status": invoice.payment_status,
                "issue_date": invoice.issue_date,
                "due_date": invoice.due_date,
                "paid_date": invoice.paid_date,
            }
        )

    result = []
    for cid, data in contract_data.items():
        unpaid = data["total_invoiced"] - data["total_paid"]
        result.append(
            {
                "contract_id": cid,
                "contract_code": data["contract_code"],
                "customer_id": data["customer_id"],
                "customer_name": data["customer_name"],
                "total_invoiced": float(data["total_invoiced"]),
                "total_paid": float(data["total_paid"]),
                "total_unpaid": float(unpaid),
                "invoice_count": len(data["invoices"]),
                "invoices": data["invoices"],
            }
        )

    return ResponseModel(
        code=200,
        message="success",
        data={"reconciliation": result},
    )


@router.get("/payments/records", response_model=PaginatedResponse)
def get_payment_records(
    *,
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    contract_id: Optional[int] = Query(None, description="合同ID筛选"),
    project_id: Optional[int] = Query(None, description="项目ID筛选"),
    customer_id: Optional[int] = Query(None, description="客户ID筛选"),
    payment_status: Optional[str] = Query(None, description="收款状态筛选"),
    start_date: Optional[date] = Query(None, description="开始日期"),
    end_date: Optional[date] = Query(None, description="结束日期"),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    获取回款记录列表（基于发票）
    Issue 7.1: 已集成数据权限过滤（财务和销售总监可以看到所有收款数据）
    """
    query = db.query(Invoice).filter(Invoice.status == "ISSUED")

    # Issue 7.1: 应用财务数据权限过滤（财务和销售总监可以看到所有收款数据）
    query = _apply_invoice_scope(query, current_user, db)

    if contract_id:
        query = query.filter(Invoice.contract_id == contract_id)

    if project_id:
        query = query.filter(Invoice.project_id == project_id)

    if customer_id:
        query = query.join(Contract).filter(Contract.customer_id == customer_id)

    if payment_status:
        query = query.filter(Invoice.payment_status == payment_status)

    if start_date:
        query = query.filter(Invoice.paid_date >= start_date)

    if end_date:
        query = query.filter(Invoice.paid_date <= end_date)

    total = query.count()
    invoices = apply_pagination(
        query.order_by(desc(Invoice.paid_date)), pagination.offset, pagination.limit
    ).all()

    items = []
    for invoice in invoices:
        contract = invoice.contract
        items.append(
            {
                "id": invoice.id,
                "invoice_code": invoice.invoice_code,
                "contract_id": invoice.contract_id,
                "contract_code": contract.contract_code if contract else None,
                "project_id": invoice.project_id,
                "project_code": invoice.project.project_code if invoice.project else None,
                "customer_id": contract.customer_id if contract else None,
                "customer_name": (
                    contract.customer.customer_name if contract and contract.customer else None
                ),
                "invoice_amount": float(money(invoice.total_amount or invoice.amount or 0)),
                "paid_amount": float(money(invoice.paid_amount or 0)),
                "unpaid_amount": float(_invoice_unpaid(invoice)),
                "payment_status": invoice.payment_status,
                "issue_date": invoice.issue_date,
                "due_date": invoice.due_date,
                "paid_date": invoice.paid_date,
                "overdue_days": (
                    (date.today() - invoice.due_date).days
                    if invoice.due_date
                    and invoice.due_date < date.today()
                    and invoice.payment_status in ["PENDING", "PARTIAL"]
                    else None
                ),
            }
        )

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post("/payments/records", response_model=ResponseModel)
def create_payment_record(
    *,
    db: Session = Depends(deps.get_db),
    record_data: PaymentRecordCreate,
    current_user: User = Depends(security.require_permission("finance:update")),
) -> Any:
    """
    登记回款（超额硬拦截，同步合同与收款计划）
    """
    # 根据合同 ID 查找第一张仍有未收金额的已开票发票
    invoices = (
        _apply_invoice_scope(
            db.query(Invoice).filter(
                Invoice.contract_id == record_data.contract_id,
                Invoice.status == "ISSUED",
            ),
            current_user,
            db,
        )
        .order_by(Invoice.due_date, Invoice.id)
        .all()
    )
    invoice = next(
        (item for item in invoices if _invoice_unpaid(item) > money(0)), None
    )

    if not invoice:
        raise HTTPException(status_code=404, detail="发票不存在、无权访问或已全部收清")

    # IPO 内控：带条件验收尾款锁定检查（优先请求体 project_id，否则取发票/合同关联项目）
    from app.services.ipo_entry_gates import assert_payment_retention_unlocked

    retention_project_id = getattr(record_data, "project_id", None) or getattr(
        invoice, "project_id", None
    )
    assert_payment_retention_unlocked(
        db,
        tenant_id=getattr(current_user, "tenant_id", None),
        project_id=retention_project_id,
    )

    old_value = _invoice_audit_value(invoice)
    payment_note = f"收款记录：{record_data.payment_date}, 金额：{record_data.amount}"
    if record_data.payment_method:
        payment_note += f", 方式：{record_data.payment_method}"
    if record_data.transaction_no:
        payment_note += f", 交易号：{record_data.transaction_no}"
    if record_data.remarks:
        payment_note += f", 备注：{record_data.remarks}"

    try:
        invoice = apply_payment_to_invoice(
            db,
            invoice,
            record_data.amount,
            record_data.payment_date,
            remark=payment_note,
        )
    except ArValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log_invoice_payment_operation(
        db,
        invoice,
        SalesOperationType.CREATE,
        current_user,
        old_value,
        _invoice_audit_value(invoice),
        "登记回款",
        remark=payment_note,
    )
    db.commit()

    new_paid = _invoice_paid(invoice)
    total = _invoice_total(invoice)
    return ResponseModel(
        code=200,
        message="回款登记成功",
        data={
            "invoice_id": invoice.id,
            "paid_amount": float(new_paid),
            "payment_status": invoice.payment_status,
            "unpaid_amount": float(money(total - new_paid)),
        },
    )


@router.get("/payments/records/{payment_id}", response_model=ResponseModel)
def get_payment_detail(
    *,
    db: Session = Depends(deps.get_db),
    payment_id: int,
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    获取回款详情（基于发票ID）
    """
    invoice = _apply_invoice_scope(
        db.query(Invoice)
        .options(joinedload(Invoice.contract), joinedload(Invoice.project))
        .filter(Invoice.id == payment_id),
        current_user,
        db,
    )
    invoice = invoice.first()
    if not invoice:
        raise HTTPException(status_code=404, detail="发票不存在或无权访问")

    contract = invoice.contract
    project = invoice.project

    total = invoice.total_amount or invoice.amount or Decimal("0")
    paid = invoice.paid_amount or Decimal("0")
    unpaid = total - paid

    overdue_days = None
    if (
        invoice.due_date
        and invoice.due_date < date.today()
        and invoice.payment_status in ["PENDING", "PARTIAL"]
    ):
        overdue_days = (date.today() - invoice.due_date).days

    return ResponseModel(
        code=200,
        message="success",
        data={
            "id": invoice.id,
            "invoice_code": invoice.invoice_code,
            "contract_id": invoice.contract_id,
            "contract_code": contract.contract_code if contract else None,
            "project_id": invoice.project_id,
            "project_code": project.project_code if project else None,
            "customer_id": contract.customer_id if contract else None,
            "customer_name": (
                contract.customer.customer_name if contract and contract.customer else None
            ),
            "invoice_amount": float(total),
            "paid_amount": float(paid),
            "unpaid_amount": float(unpaid),
            "payment_status": invoice.payment_status,
            "issue_date": invoice.issue_date,
            "due_date": invoice.due_date,
            "paid_date": invoice.paid_date,
            "overdue_days": overdue_days,
            "remark": invoice.remark,
        },
    )


@router.put("/payments/records/{payment_id}", response_model=ResponseModel)
def update_payment_record(
    *,
    db: Session = Depends(deps.get_db),
    payment_id: int,
    record_data: PaymentRecordUpdate,
    current_user: User = Depends(security.require_permission("finance:update")),
) -> Any:
    """更新回款记录（当前以发票收款字段承载）。"""
    invoice = _get_scoped_invoice(db, payment_id, current_user)
    old_value = _invoice_audit_value(invoice)

    update_data = record_data.model_dump(exclude_unset=True)
    note_parts = []
    if update_data.get("payment_method"):
        note_parts.append(f"方式：{update_data['payment_method']}")
    if update_data.get("transaction_no"):
        note_parts.append(f"交易号：{update_data['transaction_no']}")
    if update_data.get("remarks"):
        note_parts.append(f"备注：{update_data['remarks']}")
    remark = ("回款记录更新：" + "，".join(note_parts)) if note_parts else None

    try:
        if "amount" in update_data and update_data["amount"] is not None:
            paid_date = update_data.get("payment_date") or invoice.paid_date or date.today()
            invoice = apply_payment_to_invoice(
                db,
                invoice,
                update_data["amount"],
                paid_date,
                remark=remark,
                replace=True,
            )
        elif update_data.get("payment_date"):
            invoice.paid_date = update_data["payment_date"]
            sync_contract_from_invoices(db, invoice.contract_id)
            sync_payment_plan_from_invoice(db, invoice)
        if update_data.get("payment_status") and "amount" not in update_data:
            invoice.payment_status = update_data["payment_status"]
    except ArValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log_invoice_payment_operation(
        db,
        invoice,
        SalesOperationType.UPDATE,
        current_user,
        old_value,
        _invoice_audit_value(invoice),
        "更新回款记录",
        remark="；".join(note_parts) if note_parts else None,
    )
    db.commit()
    db.refresh(invoice)

    total = _invoice_total(invoice)
    paid = _invoice_paid(invoice)
    return ResponseModel(
        code=200,
        message="回款记录更新成功",
        data={
            "id": invoice.id,
            "invoice_id": invoice.id,
            "paid_amount": float(paid),
            "payment_status": invoice.payment_status,
            "unpaid_amount": float(money(total - paid)),
            "paid_date": invoice.paid_date,
        },
    )


@router.delete("/payments/records/{payment_id}", response_model=ResponseModel)
def delete_payment_record(
    *,
    db: Session = Depends(deps.get_db),
    payment_id: int,
    current_user: User = Depends(security.require_permission("finance:delete")),
) -> Any:
    """删除回款记录（清空发票上的收款信息，不删除发票）。"""
    invoice = _get_scoped_invoice(db, payment_id, current_user)
    old_value = _invoice_audit_value(invoice)

    try:
        invoice = clear_invoice_payment(db, invoice)
    except ArValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    invoice.remark = (invoice.remark or "") + "\n回款记录已删除"
    _log_invoice_payment_operation(
        db,
        invoice,
        SalesOperationType.DELETE,
        current_user,
        old_value,
        _invoice_audit_value(invoice),
        "删除回款记录",
        remark=f"payment_id={payment_id}",
    )
    db.commit()

    return ResponseModel(
        code=200,
        message="回款记录删除成功",
        data={"id": payment_id, "invoice_id": invoice.id},
    )


@router.put("/payments/records/{payment_id}/match-invoice", response_model=ResponseModel)
def match_payment_to_invoice(
    *,
    db: Session = Depends(deps.get_db),
    payment_id: int,
    invoice_id: int = Query(..., description="发票ID"),
    match_amount: Optional[Decimal] = Query(None, description="核销金额，不指定则核销全部未收金额"),
    current_user: User = Depends(security.require_permission("finance:update")),
) -> Any:
    """
    核销发票（将回款记录与发票关联）
    注意：这里 payment_id 实际上是发票ID，用于保持API路径一致性
    """
    if payment_id != invoice_id:
        raise HTTPException(status_code=400, detail="回款记录与发票不匹配")

    invoice = _get_scoped_invoice(db, invoice_id, current_user)

    if invoice.status != "ISSUED":
        raise HTTPException(status_code=400, detail="只有已开票的发票才能核销")

    try:
        ensure_not_already_paid(invoice)
    except ArValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    old_value = _invoice_audit_value(invoice)
    unpaid = _invoice_unpaid(invoice)
    amount_to_apply = match_amount if match_amount is not None else unpaid

    try:
        invoice = apply_payment_to_invoice(
            db,
            invoice,
            amount_to_apply,
            date.today(),
            remark=f"发票核销 matched_amount={amount_to_apply}",
        )
    except ArValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log_invoice_payment_operation(
        db,
        invoice,
        SalesOperationType.STATUS_CHANGE,
        current_user,
        old_value,
        _invoice_audit_value(invoice),
        f"发票核销：{old_value.get('payment_status')} → {invoice.payment_status}",
        remark=f"matched_amount={amount_to_apply}",
    )
    db.commit()

    return ResponseModel(
        code=200,
        message="发票核销成功",
        data={
            "invoice_id": invoice.id,
            "matched_amount": float(money(amount_to_apply)),
            "paid_amount": float(_invoice_paid(invoice)),
            "payment_status": invoice.payment_status,
        },
    )
