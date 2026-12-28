"""工作台汇总。"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.ap_three_way_match import (
    ApMatchRecord,
    ApPayableLedger,
    ApVendorInvoice,
)
from app.services.ap_three_way_match.constants import (
    INVOICE_STATUS_DRAFT,
    INVOICE_STATUS_PENDING_MATCH,
    LEDGER_OPEN,
    LEDGER_PARTIAL,
    MATCH_MISMATCH_BLOCKED,
)
from app.services.ap_three_way_match.payable_service import month_payable_total


def summary(db: Session, tenant_id: int) -> dict:
    pending = (
        db.query(ApVendorInvoice)
        .filter(
            ApVendorInvoice.tenant_id == tenant_id,
            ApVendorInvoice.status.in_(
                [INVOICE_STATUS_DRAFT, INVOICE_STATUS_PENDING_MATCH]
            ),
        )
        .count()
    )
    blocked = (
        db.query(ApMatchRecord)
        .filter(
            ApMatchRecord.tenant_id == tenant_id,
            ApMatchRecord.status == MATCH_MISMATCH_BLOCKED,
        )
        .count()
    )
    month_total = month_payable_total(db, tenant_id)
    today = date.today()
    overdue_rows = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.tenant_id == tenant_id,
            ApPayableLedger.status.in_([LEDGER_OPEN, LEDGER_PARTIAL]),
            ApPayableLedger.due_date < today,
        )
        .all()
    )
    overdue_total = sum(
        (Decimal(str(r.open_amount or 0)) for r in overdue_rows), Decimal("0")
    )
    open_rows = (
        db.query(ApPayableLedger)
        .filter(
            ApPayableLedger.tenant_id == tenant_id,
            ApPayableLedger.status.in_([LEDGER_OPEN, LEDGER_PARTIAL]),
        )
        .all()
    )
    open_total = sum(
        (Decimal(str(r.open_amount or 0)) for r in open_rows), Decimal("0")
    )
    return {
        "pending_match_invoices": pending,
        "blocked_exceptions": blocked,
        "month_payable_total": month_total,
        "overdue_payable_total": overdue_total,
        "open_payable_total": open_total,
        "generated_at": datetime.utcnow().isoformat(),
    }
