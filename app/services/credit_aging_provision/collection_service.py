# -*- coding: utf-8 -*-
"""逾期催收函/催收记录台账。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.credit_aging_provision import CapCollectionRecord
from app.services.credit_aging_provision.amounts import money
from app.services.credit_aging_provision.audit import write_audit
from app.services.credit_aging_provision.constants import COLLECTION_ACTIONS


def create_collection_record(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    customer_id: int,
    action_type: str,
    action_date: date,
    content: str,
    overdue_amount: Decimal = Decimal("0"),
    invoice_id: Optional[int] = None,
    channel: str = "LETTER",
    follow_up_date: Optional[date] = None,
    result: str = "PENDING",
) -> CapCollectionRecord:
    if action_type not in COLLECTION_ACTIONS:
        raise ValueError(f"无效催收动作: {action_type}")
    row = CapCollectionRecord(
        tenant_id=tenant_id,
        customer_id=customer_id,
        invoice_id=invoice_id,
        action_type=action_type,
        action_date=action_date,
        channel=channel or "LETTER",
        content=content or "",
        overdue_amount=money(overdue_amount),
        follow_up_date=follow_up_date,
        result=result or "PENDING",
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="CREATE_COLLECTION",
        entity_type="CapCollectionRecord",
        entity_id=row.id,
        customer_id=customer_id,
        detail=action_type,
    )
    return row


def list_collection_records(
    db: Session,
    tenant_id: int,
    customer_id: Optional[int] = None,
) -> List[CapCollectionRecord]:
    q = db.query(CapCollectionRecord).filter(
        CapCollectionRecord.tenant_id == tenant_id
    )
    if customer_id is not None:
        q = q.filter(CapCollectionRecord.customer_id == customer_id)
    return q.order_by(CapCollectionRecord.action_date.desc(), CapCollectionRecord.id.desc()).all()


def serialize_collection(row: CapCollectionRecord) -> Dict[str, Any]:
    return {
        "id": row.id,
        "customer_id": row.customer_id,
        "invoice_id": row.invoice_id,
        "action_type": row.action_type,
        "action_date": row.action_date.isoformat() if row.action_date else None,
        "channel": row.channel,
        "content": row.content,
        "overdue_amount": money(row.overdue_amount),
        "follow_up_date": row.follow_up_date.isoformat() if row.follow_up_date else None,
        "result": row.result,
        "created_by": row.created_by,
    }
