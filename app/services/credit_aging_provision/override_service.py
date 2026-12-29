# -*- coding: utf-8 -*-
"""超限特批申请、审批与留痕。"""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.credit_aging_provision import CapOverrideRequest
from app.services.credit_aging_provision.amounts import money
from app.services.credit_aging_provision.audit import write_audit
from app.services.credit_aging_provision.credit_service import check_credit


def _next_request_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(CapOverrideRequest)
        .filter(CapOverrideRequest.tenant_id == tenant_id)
        .count()
    )
    return f"CAPOV{datetime.now().strftime('%Y%m%d')}{count + 1:04d}"


def submit_override(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    customer_id: int,
    proposed_amount: Decimal,
    justification: str,
    business_type: str = "CONTRACT",
    business_ref: str = "",
) -> CapOverrideRequest:
    check = check_credit(db, tenant_id, customer_id, proposed_amount)
    if check["allowed"]:
        raise ValueError("当前无需特批，信用校验已通过")
    if not justification or not justification.strip():
        raise ValueError("特批说明不能为空")

    snapshot = {
        "reasons": check["reasons"],
        "profile": {
            k: (str(v) if isinstance(v, Decimal) else v)
            for k, v in check["profile"].items()
            if k != "invoices"
        },
        "proposed_amount": str(money(proposed_amount)),
    }
    row = CapOverrideRequest(
        tenant_id=tenant_id,
        customer_id=customer_id,
        request_no=_next_request_no(db, tenant_id),
        reason_codes=",".join(check["reasons"]),
        proposed_amount=money(proposed_amount),
        business_type=business_type or "CONTRACT",
        business_ref=business_ref or "",
        justification=justification.strip(),
        status="PENDING",
        requester_id=actor_id,
        snapshot_json=json.dumps(snapshot, ensure_ascii=False),
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="SUBMIT_OVERRIDE",
        entity_type="CapOverrideRequest",
        entity_id=row.id,
        customer_id=customer_id,
        detail=row.request_no,
    )
    return row


def review_override(
    db: Session,
    tenant_id: int,
    actor_id: int,
    override_id: int,
    *,
    approve: bool,
    review_note: str = "",
) -> CapOverrideRequest:
    row = (
        db.query(CapOverrideRequest)
        .filter(
            CapOverrideRequest.id == override_id,
            CapOverrideRequest.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise ValueError("特批申请不存在")
    if row.status != "PENDING":
        raise ValueError(f"当前状态不可审批: {row.status}")
    if row.requester_id == actor_id:
        raise ValueError("申请人不能审批自己的特批单")

    row.status = "APPROVED" if approve else "REJECTED"
    row.reviewer_id = actor_id
    row.reviewed_at = datetime.now()
    row.review_note = review_note or ""
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="APPROVE_OVERRIDE" if approve else "REJECT_OVERRIDE",
        entity_type="CapOverrideRequest",
        entity_id=row.id,
        customer_id=row.customer_id,
        detail=row.review_note,
    )
    db.flush()
    return row


def list_overrides(
    db: Session,
    tenant_id: int,
    status: Optional[str] = None,
) -> List[CapOverrideRequest]:
    q = db.query(CapOverrideRequest).filter(CapOverrideRequest.tenant_id == tenant_id)
    if status:
        q = q.filter(CapOverrideRequest.status == status)
    return q.order_by(CapOverrideRequest.id.desc()).all()


def serialize_override(row: CapOverrideRequest) -> Dict[str, Any]:
    return {
        "id": row.id,
        "request_no": row.request_no,
        "customer_id": row.customer_id,
        "reason_codes": row.reason_codes.split(",") if row.reason_codes else [],
        "proposed_amount": money(row.proposed_amount),
        "business_type": row.business_type,
        "business_ref": row.business_ref,
        "justification": row.justification,
        "status": row.status,
        "requester_id": row.requester_id,
        "reviewer_id": row.reviewer_id,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "review_note": row.review_note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
