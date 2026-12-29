"""付款申请、审批与核销（防超付）。"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.ap_three_way_match import (
    ApExceptionApproval,
    ApPayableLedger,
    ApPaymentAllocation,
    ApPaymentRequest,
)
from app.models.user import User
from app.schemas.ap_three_way_match import ApPaymentRequestCreate
from app.services.ap_three_way_match.constants import (
    EXCEPTION_APPROVED,
    EXCEPTION_PREPAY,
    PAYMENT_APPROVED,
    PAYMENT_DRAFT,
    PAYMENT_PAID,
    PAYMENT_PENDING,
    PAYMENT_REJECTED,
)
from app.services.ap_three_way_match.numbers import next_no
from app.services.ap_three_way_match.payable_service import refresh_ledger_status
from app.services.ap_three_way_match.rules import can_allocate


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _lock_ledger(db: Session, tenant_id: int, ledger_id: int) -> ApPayableLedger:
    row = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.id == ledger_id,
            ApPayableLedger.tenant_id == tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail=f"应付台账不存在: {ledger_id}")
    return row


def create_payment_request(
    db: Session, user: User, payload: ApPaymentRequestCreate
) -> ApPaymentRequest:
    if not payload.allocations:
        raise HTTPException(status_code=422, detail="必须指定核销明细")

    total_alloc = sum(
        (Decimal(str(a.allocate_amount)) for a in payload.allocations), Decimal("0")
    )
    request_amount = Decimal(str(payload.request_amount))
    if total_alloc != request_amount:
        raise HTTPException(status_code=422, detail="核销合计必须等于申请金额")

    # 防超付：逐笔校验未付余额
    for alloc in payload.allocations:
        ledger = _lock_ledger(db, user.tenant_id, alloc.ledger_id)
        if ledger.supplier_id != payload.supplier_id:
            raise HTTPException(status_code=422, detail="核销台账供应商不一致")
        amount = Decimal(str(alloc.allocate_amount))
        if not can_allocate(Decimal(str(ledger.open_amount)), amount):
            raise HTTPException(
                status_code=422,
                detail=f"禁止超付：台账 {ledger.ledger_no} 未付 {ledger.open_amount}",
            )

    payment = ApPaymentRequest(
        tenant_id=user.tenant_id,
        payment_no=next_no(db, ApPaymentRequest, user.tenant_id, "APP", "payment_no"),
        supplier_id=payload.supplier_id,
        request_amount=request_amount,
        paid_amount=Decimal("0"),
        currency=payload.currency or "CNY",
        status=PAYMENT_DRAFT,
        payment_date=payload.payment_date,
        is_installment=bool(payload.is_installment),
        remark=payload.remark,
        requested_by=user.id,
    )
    db.add(payment)
    db.flush()
    for alloc in payload.allocations:
        db.add(
            ApPaymentAllocation(
                tenant_id=user.tenant_id,
                payment_id=payment.id,
                ledger_id=alloc.ledger_id,
                allocate_amount=Decimal(str(alloc.allocate_amount)),
                is_prepay_offset=bool(alloc.is_prepay_offset),
            )
        )
    db.commit()
    return get_payment(db, user.tenant_id, payment.id)


def submit_payment(db: Session, user: User, payment_id: int) -> ApPaymentRequest:
    payment = get_payment(db, user.tenant_id, payment_id)
    if payment.status != PAYMENT_DRAFT:
        raise HTTPException(status_code=422, detail="仅草稿可提交审批")
    # 无入库且非特批预付的应付禁止付款 —— 台账入账时已硬拦截；此处再校验特批预付
    for alloc in payment.allocations:
        ledger = alloc.ledger
        if ledger and ledger.match_id is None:
            approved = (
                db.query(ApExceptionApproval)
                .filter(
                    ApExceptionApproval.tenant_id == user.tenant_id,
                    ApExceptionApproval.invoice_id == ledger.invoice_id,
                    ApExceptionApproval.exception_type == EXCEPTION_PREPAY,
                    ApExceptionApproval.status == EXCEPTION_APPROVED,
                )
                .first()
            )
            if not approved:
                raise HTTPException(
                    status_code=422,
                    detail="无入库记录禁止发起付款（预付须特批）",
                )
    payment.status = PAYMENT_PENDING
    db.commit()
    db.refresh(payment)
    return payment


def decide_payment(
    db: Session,
    user: User,
    payment_id: int,
    approve: bool,
    note: Optional[str],
) -> ApPaymentRequest:
    payment = get_payment(db, user.tenant_id, payment_id)
    if payment.status != PAYMENT_PENDING:
        raise HTTPException(status_code=422, detail="仅待审批付款可处理")
    payment.approved_by = user.id
    payment.approved_at = _utc_now()
    payment.approval_note = note
    payment.status = PAYMENT_APPROVED if approve else PAYMENT_REJECTED
    db.commit()
    db.refresh(payment)
    return payment


def execute_payment(db: Session, user: User, payment_id: int) -> ApPaymentRequest:
    """审批通过后核销，防超付。"""
    payment = get_payment(db, user.tenant_id, payment_id)
    if payment.status != PAYMENT_APPROVED:
        raise HTTPException(status_code=422, detail="仅已审批付款可执行核销")

    paid_total = Decimal("0")
    for alloc in payment.allocations:
        ledger = _lock_ledger(db, user.tenant_id, alloc.ledger_id)
        amount = Decimal(str(alloc.allocate_amount))
        if not can_allocate(Decimal(str(ledger.open_amount)), amount):
            raise HTTPException(
                status_code=422,
                detail=f"禁止超付：台账 {ledger.ledger_no} 余额不足",
            )
        ledger.paid_amount = Decimal(str(ledger.paid_amount or 0)) + amount
        ledger.open_amount = Decimal(str(ledger.open_amount or 0)) - amount
        if alloc.is_prepay_offset:
            ledger.prepay_offset_amount = (
                Decimal(str(ledger.prepay_offset_amount or 0)) + amount
            )
            _mark_prepay_offset(db, user.tenant_id, ledger.invoice_id)
        refresh_ledger_status(ledger)
        paid_total += amount

    payment.paid_amount = paid_total
    payment.status = PAYMENT_PAID
    db.commit()
    return get_payment(db, user.tenant_id, payment.id)


def _mark_prepay_offset(db: Session, tenant_id: int, invoice_id: int) -> None:
    rows = (
        db.query(ApExceptionApproval)
        .filter(
            ApExceptionApproval.tenant_id == tenant_id,
            ApExceptionApproval.invoice_id == invoice_id,
            ApExceptionApproval.exception_type == EXCEPTION_PREPAY,
            ApExceptionApproval.status == EXCEPTION_APPROVED,
            ApExceptionApproval.prepay_offset_done.is_(False),
        )
        .all()
    )
    for row in rows:
        row.prepay_offset_done = True


def get_payment(db: Session, tenant_id: int, payment_id: int) -> ApPaymentRequest:
    row = (
        db.query(ApPaymentRequest)
        .options(
            joinedload(ApPaymentRequest.allocations).joinedload(
                ApPaymentAllocation.ledger
            )
        )
        .filter(
            ApPaymentRequest.id == payment_id,
            ApPaymentRequest.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="付款申请不存在")
    return row


def list_payments(
    db: Session,
    tenant_id: int,
    *,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Tuple[List[ApPaymentRequest], int]:
    q = db.query(ApPaymentRequest).filter(ApPaymentRequest.tenant_id == tenant_id)
    if status_filter:
        q = q.filter(ApPaymentRequest.status == status_filter)
    total = q.count()
    items = (
        q.options(joinedload(ApPaymentRequest.allocations))
        .order_by(ApPaymentRequest.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total
