"""差异特批与预付特批。"""

from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.ap_three_way_match import (
    ApExceptionApproval,
    ApMatchRecord,
    ApVendorInvoice,
)
from app.models.user import User
from app.schemas.ap_three_way_match import ApExceptionRequestCreate
from app.services.ap_three_way_match.constants import (
    EXCEPTION_APPROVED,
    EXCEPTION_MISMATCH,
    EXCEPTION_PENDING,
    EXCEPTION_PREPAY,
    EXCEPTION_REJECTED,
    INVOICE_STATUS_EXCEPTION_APPROVED,
    MATCH_EXCEPTION_APPROVED,
    MATCH_MISMATCH_BLOCKED,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def request_exception(
    db: Session, user: User, payload: ApExceptionRequestCreate
) -> ApExceptionApproval:
    if payload.exception_type not in (EXCEPTION_MISMATCH, EXCEPTION_PREPAY):
        raise HTTPException(status_code=422, detail="无效的特批类型")
    if not payload.match_id and not payload.invoice_id:
        raise HTTPException(status_code=422, detail="必须指定匹配单或发票")

    if payload.match_id:
        match = (
            db.query(ApMatchRecord)
            .filter(
                ApMatchRecord.id == payload.match_id,
                ApMatchRecord.tenant_id == user.tenant_id,
            )
            .first()
        )
        if not match:
            raise HTTPException(status_code=404, detail="匹配记录不存在")
        if (
            payload.exception_type == EXCEPTION_MISMATCH
            and match.status != MATCH_MISMATCH_BLOCKED
        ):
            raise HTTPException(status_code=422, detail="仅阻断状态可申请差异特批")

    if payload.invoice_id:
        invoice = (
            db.query(ApVendorInvoice)
            .filter(
                ApVendorInvoice.id == payload.invoice_id,
                ApVendorInvoice.tenant_id == user.tenant_id,
            )
            .first()
        )
        if not invoice:
            raise HTTPException(status_code=404, detail="发票不存在")
        if payload.exception_type == EXCEPTION_PREPAY and not invoice.is_prepayment:
            raise HTTPException(status_code=422, detail="非预付发票不可走预付特批通道")

    row = ApExceptionApproval(
        tenant_id=user.tenant_id,
        match_id=payload.match_id,
        invoice_id=payload.invoice_id,
        exception_type=payload.exception_type,
        reason=payload.reason.strip(),
        status=EXCEPTION_PENDING,
        requested_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def decide_exception(
    db: Session, user: User, exception_id: int, approve: bool, note: Optional[str]
) -> ApExceptionApproval:
    row = (
        db.query(ApExceptionApproval)
        .filter(
            ApExceptionApproval.id == exception_id,
            ApExceptionApproval.tenant_id == user.tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="特批申请不存在")
    if row.status != EXCEPTION_PENDING:
        raise HTTPException(status_code=422, detail="特批已处理")

    row.approved_by = user.id
    row.approved_at = _utc_now()
    row.approval_note = note
    if not approve:
        row.status = EXCEPTION_REJECTED
        db.commit()
        db.refresh(row)
        return row

    row.status = EXCEPTION_APPROVED
    if row.exception_type == EXCEPTION_MISMATCH and row.match_id:
        match = (
            db.query(ApMatchRecord)
            .filter(
                ApMatchRecord.id == row.match_id,
                ApMatchRecord.tenant_id == user.tenant_id,
            )
            .first()
        )
        if match:
            match.status = MATCH_EXCEPTION_APPROVED
            invoice = (
                db.query(ApVendorInvoice)
                .filter(ApVendorInvoice.id == match.invoice_id)
                .first()
            )
            if invoice:
                invoice.status = INVOICE_STATUS_EXCEPTION_APPROVED
            from app.services.ap_three_way_match import payable_service

            payable_service.post_from_match(
                db, user, match, is_exception=True, commit=False
            )
    db.commit()
    db.refresh(row)
    return row


def list_exceptions(
    db: Session,
    tenant_id: int,
    *,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Tuple[List[ApExceptionApproval], int]:
    q = db.query(ApExceptionApproval).filter(
        ApExceptionApproval.tenant_id == tenant_id
    )
    if status_filter:
        q = q.filter(ApExceptionApproval.status == status_filter)
    total = q.count()
    items = q.order_by(ApExceptionApproval.id.desc()).offset(offset).limit(limit).all()
    return items, total
