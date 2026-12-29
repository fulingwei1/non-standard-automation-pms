# -*- coding: utf-8 -*-
"""预算占用（冻结）与核销（入账）/释放。"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetReservation
from app.services.enterprise_budget import availability
from app.services.enterprise_budget.audit import write_audit
from app.services.enterprise_budget.constants import (
    PLAN_ACTIVE,
    RES_POSTED,
    RES_RELEASED,
    RES_RESERVED,
)
from app.services.enterprise_budget.errors import (
    EB_INVALID_STATUS,
    EB_NOT_FOUND,
    EB_TENANT_MISMATCH,
    EnterpriseBudgetError,
)
from app.services.enterprise_budget.money import money


def _get_reservation(
    db: Session, tenant_id: int, reservation_id: int
) -> EnterpriseBudgetReservation:
    row = (
        db.query(EnterpriseBudgetReservation)
        .filter(EnterpriseBudgetReservation.id == reservation_id)
        .first()
    )
    if not row:
        raise EnterpriseBudgetError(EB_NOT_FOUND, f"占用记录不存在: {reservation_id}")
    if row.tenant_id != tenant_id:
        raise EnterpriseBudgetError(EB_TENANT_MISMATCH, "租户不匹配")
    return row


def reserve(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    line_id: int,
    amount: Decimal,
    ref_type: str,
    ref_id: str,
    remark: Optional[str] = None,
) -> EnterpriseBudgetReservation:
    """申请冻结：校验可用性后增加 reserved_amount。"""
    line = availability.get_line(db, tenant_id, line_id)
    if line.plan.status != PLAN_ACTIVE:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅已生效预算可占用")
    availability.check_availability(db, tenant_id, line_id, amount)

    amt = money(amount)
    line.reserved_amount = money(line.reserved_amount) + amt
    row = EnterpriseBudgetReservation(
        tenant_id=tenant_id,
        line_id=line_id,
        amount=amt,
        status=RES_RESERVED,
        ref_type=ref_type,
        ref_id=str(ref_id),
        remark=remark,
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="RESERVE",
        entity_type="RESERVATION",
        entity_id=row.id,
        actor_id=actor_id,
        detail={"line_id": line_id, "amount": str(amt), "ref_type": ref_type, "ref_id": ref_id},
    )
    return row


def post(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    reservation_id: int,
) -> EnterpriseBudgetReservation:
    """核销入账：占用转实际。"""
    row = _get_reservation(db, tenant_id, reservation_id)
    if row.status != RES_RESERVED:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅占用中记录可核销")
    line = availability.get_line(db, tenant_id, row.line_id)
    amt = money(row.amount)
    line.reserved_amount = money(line.reserved_amount) - amt
    line.actual_amount = money(line.actual_amount) + amt
    row.status = RES_POSTED
    row.posted_at = datetime.now()
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="POST",
        entity_type="RESERVATION",
        entity_id=row.id,
        actor_id=actor_id,
        detail={"line_id": line.id, "amount": str(amt)},
    )
    return row


def release(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    reservation_id: int,
) -> EnterpriseBudgetReservation:
    """释放占用：回退 reserved_amount。"""
    row = _get_reservation(db, tenant_id, reservation_id)
    if row.status != RES_RESERVED:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅占用中记录可释放")
    line = availability.get_line(db, tenant_id, row.line_id)
    amt = money(row.amount)
    line.reserved_amount = money(line.reserved_amount) - amt
    row.status = RES_RELEASED
    row.released_at = datetime.now()
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="RELEASE",
        entity_type="RESERVATION",
        entity_id=row.id,
        actor_id=actor_id,
        detail={"line_id": line.id, "amount": str(amt)},
    )
    return row
