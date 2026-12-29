# -*- coding: utf-8 -*-
"""发出商品台账服务。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.shipped_goods_audit import ShippedGoodsLedger
from app.schemas.shipped_goods_audit import (
    ShippedGoodsLedgerAdvance,
    ShippedGoodsLedgerCreate,
    ShippedGoodsLedgerUpdate,
    ShippedGoodsLedgerWriteOff,
)
from app.services.shipped_goods_audit.numbers import build_no

OPEN_STATUSES = ("SHIPPED", "IN_TRANSIT", "SITE_STORED", "OVERDUE")
ADVANCE_FLOW = {
    "SHIPPED": {"IN_TRANSIT", "SITE_STORED"},
    "IN_TRANSIT": {"SITE_STORED", "OVERDUE"},
    "SITE_STORED": {"OVERDUE", "FINAL_ACCEPTED"},
    "OVERDUE": {"FINAL_ACCEPTED", "SITE_STORED"},
}


def calc_overdue_level(ship_date: date, as_of: date | None = None) -> str:
    base = as_of or date.today()
    days = (base - ship_date).days
    if days > 365:
        return "D365"
    if days > 180:
        return "D180"
    if days > 90:
        return "D90"
    return "NONE"


def calc_site_days(
    receive_date: date | None,
    as_of: date | None = None,
) -> int:
    if not receive_date:
        return 0
    base = as_of or date.today()
    return max(0, (base - receive_date).days)


def _next_ledger_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(ShippedGoodsLedger)
        .filter(ShippedGoodsLedger.tenant_id == tenant_id)
        .count()
    )
    return build_no("SGL", count + 1)


def _demo_reminder(ledger: ShippedGoodsLedger, as_of: date | None = None) -> str:
    if not ledger.is_demo_loan:
        return "NONE"
    due = ledger.demo_due_date
    if not due:
        return "NONE"
    base = as_of or date.today()
    if base >= due:
        return "RECALL_DUE" if ledger.status in OPEN_STATUSES else "CONVERT_SALES"
    return "NONE"


def create_ledger(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: ShippedGoodsLedgerCreate,
) -> ShippedGoodsLedger:
    row = ShippedGoodsLedger(
        tenant_id=tenant_id,
        ledger_no=_next_ledger_no(db, tenant_id),
        project_id=payload.project_id,
        machine_id=payload.machine_id,
        customer_id=payload.customer_id,
        delivery_order_id=payload.delivery_order_id,
        project_code=payload.project_code,
        machine_code=payload.machine_code,
        equipment_name=payload.equipment_name,
        customer_name=payload.customer_name,
        book_amount=payload.book_amount or Decimal("0.00"),
        status="SHIPPED",
        ship_date=payload.ship_date,
        site_address=payload.site_address,
        site_keeper=payload.site_keeper,
        is_demo_loan=payload.is_demo_loan,
        demo_due_date=payload.demo_due_date,
        demo_reminder_status="NONE",
        overdue_level=calc_overdue_level(payload.ship_date),
        notes=payload.notes,
        created_by=user_id,
        is_active=True,
    )
    row.demo_reminder_status = _demo_reminder(row)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_ledger(
    db: Session,
    row: ShippedGoodsLedger,
    payload: ShippedGoodsLedgerUpdate,
) -> ShippedGoodsLedger:
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(row, key, value)
    row.overdue_level = calc_overdue_level(row.ship_date)
    row.demo_reminder_status = _demo_reminder(row)
    if row.receive_date and row.site_days is None:
        row.site_days = calc_site_days(row.receive_date)
    db.commit()
    db.refresh(row)
    return row


def advance_ledger(
    db: Session,
    row: ShippedGoodsLedger,
    payload: ShippedGoodsLedgerAdvance,
) -> ShippedGoodsLedger:
    target = payload.target_status
    allowed = ADVANCE_FLOW.get(row.status, set())
    if target not in allowed and target != row.status:
        raise ValueError(f"不可从 {row.status} 流转到 {target}")

    as_of = payload.as_of_date or date.today()
    if payload.receive_date:
        row.receive_date = payload.receive_date
    if payload.site_address is not None:
        row.site_address = payload.site_address
    if payload.site_keeper is not None:
        row.site_keeper = payload.site_keeper
    if payload.site_days is not None:
        row.site_days = payload.site_days
    elif row.receive_date:
        row.site_days = calc_site_days(row.receive_date, as_of)

    if target == "FINAL_ACCEPTED":
        row.final_accept_date = payload.final_accept_date or as_of
        row.overdue_level = "NONE"
    else:
        row.overdue_level = calc_overdue_level(row.ship_date, as_of)
        if target == "SITE_STORED" and row.overdue_level in ("D90", "D180", "D365"):
            target = "OVERDUE"

    row.status = target
    row.demo_reminder_status = _demo_reminder(row, as_of)
    db.commit()
    db.refresh(row)
    return row


def write_off_ledger(
    db: Session,
    row: ShippedGoodsLedger,
    payload: ShippedGoodsLedgerWriteOff,
) -> ShippedGoodsLedger:
    if row.status not in ("FINAL_ACCEPTED", "OVERDUE", "SITE_STORED"):
        raise ValueError("仅终验/现场存放/超期台账可核销转成本")
    row.status = "WRITTEN_OFF"
    row.write_off_amount = payload.write_off_amount
    row.final_accept_date = payload.final_accept_date or date.today()
    if payload.notes:
        row.notes = ((row.notes or "") + "\n" + payload.notes).strip()
    row.overdue_level = "NONE"
    row.demo_reminder_status = _demo_reminder(row)
    db.commit()
    db.refresh(row)
    return row


def refresh_overdue(
    db: Session,
    tenant_id: int,
    as_of: Optional[date] = None,
) -> int:
    """批量刷新超期级别与 Demo 提醒。"""
    base = as_of or date.today()
    rows = (
        db.query(ShippedGoodsLedger)
        .filter(
            ShippedGoodsLedger.tenant_id == tenant_id,
            ShippedGoodsLedger.is_active.is_(True),
            ShippedGoodsLedger.status.in_(OPEN_STATUSES),
        )
        .all()
    )
    updated = 0
    for row in rows:
        level = calc_overdue_level(row.ship_date, base)
        reminder = _demo_reminder(row, base)
        site_days = calc_site_days(row.receive_date, base)
        changed = False
        if row.overdue_level != level:
            row.overdue_level = level
            changed = True
        if level != "NONE" and row.status in ("SHIPPED", "IN_TRANSIT", "SITE_STORED"):
            row.status = "OVERDUE"
            changed = True
        if row.demo_reminder_status != reminder:
            row.demo_reminder_status = reminder
            changed = True
        if row.receive_date and row.site_days != site_days:
            row.site_days = site_days
            changed = True
        if changed:
            updated += 1
    if updated:
        db.commit()
    return updated


def get_ledger(db: Session, ledger_id: int) -> ShippedGoodsLedger | None:
    return db.query(ShippedGoodsLedger).filter(ShippedGoodsLedger.id == ledger_id).first()
