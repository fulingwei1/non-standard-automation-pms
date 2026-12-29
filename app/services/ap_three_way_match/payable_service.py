"""应付台账生成与账龄。"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range
from app.models.ap_three_way_match import ApMatchRecord, ApPayableLedger, ApVendorInvoice
from app.models.user import User
from app.services.ap_three_way_match.constants import (
    INVOICE_STATUS_POSTED,
    LEDGER_OPEN,
    LEDGER_PAID,
    LEDGER_PARTIAL,
    MATCH_EXCEPTION_APPROVED,
    MATCH_MATCHED,
)
from app.services.ap_three_way_match.numbers import next_no
from app.services.ap_three_way_match.rules import aging_bucket


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def post_from_match(
    db: Session,
    user: User,
    match: ApMatchRecord,
    *,
    is_exception: bool = False,
    commit: bool = True,
    due_days: int = 30,
) -> ApPayableLedger:
    if match.status not in (MATCH_MATCHED, MATCH_EXCEPTION_APPROVED):
        raise HTTPException(status_code=422, detail="匹配未通过，禁止生成应付台账")

    existing = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.tenant_id == user.tenant_id,
            ApPayableLedger.invoice_id == match.invoice_id,
        )
        .first()
    )
    if existing:
        return existing

    amount = Decimal(str(match.invoice_amount or 0))
    ledger = ApPayableLedger(
        tenant_id=user.tenant_id,
        ledger_no=next_no(db, ApPayableLedger, user.tenant_id, "APL", "ledger_no"),
        match_id=match.id,
        invoice_id=match.invoice_id,
        purchase_order_id=match.purchase_order_id,
        supplier_id=match.supplier_id,
        original_amount=amount,
        paid_amount=Decimal("0"),
        open_amount=amount,
        prepay_offset_amount=Decimal("0"),
        currency="CNY",
        due_date=date.today() + timedelta(days=due_days),
        status=LEDGER_OPEN,
        is_exception=is_exception or match.status == MATCH_EXCEPTION_APPROVED,
        posted_at=_utc_now(),
        posted_by=user.id,
    )
    db.add(ledger)
    invoice = (
        db.query(ApVendorInvoice)
        .filter(ApVendorInvoice.id == match.invoice_id)
        .first()
    )
    if invoice:
        invoice.status = INVOICE_STATUS_POSTED
    if commit:
        db.commit()
        db.refresh(ledger)
    else:
        db.flush()
    return ledger


def post_matched_invoice(
    db: Session, user: User, match_id: int
) -> ApPayableLedger:
    match = (
        db.query(ApMatchRecord)
        .filter(
            ApMatchRecord.id == match_id,
            ApMatchRecord.tenant_id == user.tenant_id,
        )
        .first()
    )
    if not match:
        raise HTTPException(status_code=404, detail="匹配记录不存在")
    return post_from_match(db, user, match, is_exception=False)


def refresh_ledger_status(ledger: ApPayableLedger) -> None:
    open_amt = Decimal(str(ledger.open_amount or 0))
    paid = Decimal(str(ledger.paid_amount or 0))
    if open_amt <= 0:
        ledger.status = LEDGER_PAID
        ledger.open_amount = Decimal("0")
    elif paid > 0:
        ledger.status = LEDGER_PARTIAL
    else:
        ledger.status = LEDGER_OPEN


def list_ledgers(
    db: Session,
    tenant_id: int,
    *,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
    as_of: Optional[date] = None,
) -> Tuple[List[Dict], int]:
    q = db.query(ApPayableLedger).filter(ApPayableLedger.tenant_id == tenant_id)
    if status_filter:
        q = q.filter(ApPayableLedger.status == status_filter)
    total = q.count()
    rows = q.order_by(ApPayableLedger.due_date.asc()).offset(offset).limit(limit).all()
    today = as_of or date.today()
    items = []
    for row in rows:
        days = (today - row.due_date).days
        items.append(
            {
                "id": row.id,
                "tenant_id": row.tenant_id,
                "ledger_no": row.ledger_no,
                "match_id": row.match_id,
                "invoice_id": row.invoice_id,
                "purchase_order_id": row.purchase_order_id,
                "supplier_id": row.supplier_id,
                "original_amount": row.original_amount,
                "paid_amount": row.paid_amount,
                "open_amount": row.open_amount,
                "prepay_offset_amount": row.prepay_offset_amount,
                "currency": row.currency,
                "due_date": row.due_date,
                "status": row.status,
                "is_exception": row.is_exception,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
                "aging_bucket": aging_bucket(max(days, 0)),
                "days_overdue": max(days, 0),
            }
        )
    return items, total


def aging_report(db: Session, tenant_id: int, as_of: Optional[date] = None) -> Dict:
    today = as_of or date.today()
    rows = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.tenant_id == tenant_id,
            ApPayableLedger.status.in_([LEDGER_OPEN, LEDGER_PARTIAL]),
        )
        .all()
    )
    buckets = {
        "0-30": {"bucket": "0-30", "count": 0, "amount": Decimal("0")},
        "31-90": {"bucket": "31-90", "count": 0, "amount": Decimal("0")},
        "91-180": {"bucket": "91-180", "count": 0, "amount": Decimal("0")},
        "181-365": {"bucket": "181-365", "count": 0, "amount": Decimal("0")},
        "365+": {"bucket": "365+", "count": 0, "amount": Decimal("0")},
    }
    for row in rows:
        days = max((today - row.due_date).days, 0)
        key = aging_bucket(days)
        buckets[key]["count"] += 1
        buckets[key]["amount"] += Decimal(str(row.open_amount or 0))
    return {"as_of": today, "buckets": list(buckets.values())}


def month_payable_total(db: Session, tenant_id: int) -> Decimal:
    start, end = get_month_range(date.today())
    rows = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.tenant_id == tenant_id,
            ApPayableLedger.posted_at >= datetime.combine(start, datetime.min.time()),
            ApPayableLedger.posted_at
            <= datetime.combine(end, datetime.max.time()),
        )
        .all()
    )
    return sum((Decimal(str(r.original_amount or 0)) for r in rows), Decimal("0"))
