# -*- coding: utf-8 -*-
"""ECN 客户签证跟踪"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.linked_impact import (
    EcnCustomerVisa,
    EcnLinkedImpactAssessment,
    VISA_PENDING,
    VISA_SIGNED,
    VISA_SUBMITTED,
)
from app.modules.ecn.services.linked_impact_calc import to_decimal, to_float


def serialize_visa(row: EcnCustomerVisa) -> Dict[str, Any]:
    return {
        "id": row.id,
        "ecn_id": row.ecn_id,
        "assessment_id": row.assessment_id,
        "project_id": row.project_id,
        "visa_no": row.visa_no,
        "visa_amount": to_float(row.visa_amount),
        "currency": row.currency or "CNY",
        "status": row.status,
        "customer_contact": row.customer_contact,
        "submitted_at": row.submitted_at.isoformat() + "Z" if row.submitted_at else None,
        "signed_at": row.signed_at.isoformat() + "Z" if row.signed_at else None,
        "signed_date": row.signed_date.isoformat() if row.signed_date else None,
        "rejection_reason": row.rejection_reason,
        "written_confirmation_ref": row.written_confirmation_ref,
        "confirmation_note": row.confirmation_note,
        "created_by": row.created_by,
        "remark": row.remark,
    }


def list_customer_visas(db: Session, ecn_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(EcnCustomerVisa)
        .filter(EcnCustomerVisa.ecn_id == ecn_id)
        .order_by(EcnCustomerVisa.id.desc())
        .all()
    )
    return [serialize_visa(r) for r in rows]


def create_customer_visa(
    db: Session,
    ecn: Ecn,
    *,
    user_id: Optional[int] = None,
    visa_amount: float = 0,
    customer_contact: Optional[str] = None,
    written_confirmation_ref: Optional[str] = None,
    confirmation_note: Optional[str] = None,
    assessment_id: Optional[int] = None,
    visa_no: Optional[str] = None,
    status: str = VISA_PENDING,
) -> Dict[str, Any]:
    if assessment_id is None:
        latest = (
            db.query(EcnLinkedImpactAssessment)
            .filter(EcnLinkedImpactAssessment.ecn_id == ecn.id)
            .order_by(EcnLinkedImpactAssessment.id.desc())
            .first()
        )
        assessment_id = latest.id if latest else None

    row = EcnCustomerVisa(
        ecn_id=ecn.id,
        assessment_id=assessment_id,
        project_id=ecn.project_id,
        visa_no=visa_no
        or f"VISA-{ecn.ecn_no}-{_utc_now().strftime('%Y%m%d%H%M%S')}",
        visa_amount=to_decimal(visa_amount),
        status=status or VISA_PENDING,
        customer_contact=customer_contact,
        written_confirmation_ref=written_confirmation_ref,
        confirmation_note=confirmation_note,
        created_by=user_id,
        submitted_at=_utc_now() if status == VISA_SUBMITTED else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_visa(row)


def update_customer_visa(
    db: Session,
    visa_id: int,
    *,
    status: Optional[str] = None,
    visa_amount: Optional[float] = None,
    customer_contact: Optional[str] = None,
    written_confirmation_ref: Optional[str] = None,
    confirmation_note: Optional[str] = None,
    rejection_reason: Optional[str] = None,
    signed_date: Optional[date] = None,
) -> Dict[str, Any]:
    row = db.query(EcnCustomerVisa).filter(EcnCustomerVisa.id == visa_id).first()
    if not row:
        raise ValueError(f"客户签证 {visa_id} 不存在")

    if status is not None:
        row.status = status
        if status == VISA_SUBMITTED and not row.submitted_at:
            row.submitted_at = _utc_now()
        if status == VISA_SIGNED:
            row.signed_at = _utc_now()
            row.signed_date = signed_date or date.today()
    if visa_amount is not None:
        row.visa_amount = to_decimal(visa_amount)
    if customer_contact is not None:
        row.customer_contact = customer_contact
    if written_confirmation_ref is not None:
        row.written_confirmation_ref = written_confirmation_ref
    if confirmation_note is not None:
        row.confirmation_note = confirmation_note
    if rejection_reason is not None:
        row.rejection_reason = rejection_reason
    if signed_date is not None:
        row.signed_date = signed_date

    db.commit()
    db.refresh(row)
    return serialize_visa(row)


def has_signed_visa(db: Session, ecn_id: int) -> bool:
    return (
        db.query(EcnCustomerVisa)
        .filter(EcnCustomerVisa.ecn_id == ecn_id, EcnCustomerVisa.status == VISA_SIGNED)
        .first()
        is not None
    )
