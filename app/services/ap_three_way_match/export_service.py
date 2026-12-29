"""IPO 采购循环四流合一审计底稿导出。"""

import csv
import json
from io import StringIO
from typing import List

from sqlalchemy.orm import Session, joinedload

from app.models.ap_three_way_match import (
    ApExceptionApproval,
    ApMatchRecord,
    ApPayableLedger,
    ApPaymentAllocation,
    ApPaymentRequest,
    ApVendorInvoice,
)
from app.models.purchase import GoodsReceipt, PurchaseOrder
from app.services.ap_three_way_match.constants import (
    EXCEPTION_APPROVED,
    EXCEPTION_PREPAY,
)


def build_audit_rows(db: Session, tenant_id: int) -> List[dict]:
    matches = (
        db.query(ApMatchRecord)
        .options(joinedload(ApMatchRecord.variances))
        .filter(ApMatchRecord.tenant_id == tenant_id)
        .order_by(ApMatchRecord.id.asc())
        .all()
    )
    rows = []
    for match in matches:
        po = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.id == match.purchase_order_id)
            .first()
        )
        invoice = (
            db.query(ApVendorInvoice)
            .filter(ApVendorInvoice.id == match.invoice_id)
            .first()
        )
        receipts = (
            db.query(GoodsReceipt)
            .filter(GoodsReceipt.order_id == match.purchase_order_id)
            .all()
        )
        ledger = (
            db.query(ApPayableLedger)
            .filter(
                ApPayableLedger.tenant_id == tenant_id,
                ApPayableLedger.match_id == match.id,
            )
            .first()
        )
        payment_nos = []
        paid = 0
        if ledger:
            allocs = (
                db.query(ApPaymentAllocation)
                .filter(ApPaymentAllocation.ledger_id == ledger.id)
                .all()
            )
            for alloc in allocs:
                payment = (
                    db.query(ApPaymentRequest)
                    .filter(ApPaymentRequest.id == alloc.payment_id)
                    .first()
                )
                if payment:
                    payment_nos.append(payment.payment_no)
            paid = ledger.paid_amount or 0

        prepay_unoffset = False
        if invoice and invoice.is_prepayment:
            pending = (
                db.query(ApExceptionApproval)
                .filter(
                    ApExceptionApproval.tenant_id == tenant_id,
                    ApExceptionApproval.invoice_id == invoice.id,
                    ApExceptionApproval.exception_type == EXCEPTION_PREPAY,
                    ApExceptionApproval.status == EXCEPTION_APPROVED,
                    ApExceptionApproval.prepay_offset_done.is_(False),
                )
                .first()
            )
            prepay_unoffset = pending is not None

        notes = []
        if match.status == "MISMATCH_BLOCKED":
            notes.append("差异阻断")
        if match.status == "EXCEPTION_APPROVED" or (ledger and ledger.is_exception):
            notes.append("特批差异单")
        if prepay_unoffset:
            notes.append("预付未核销")

        rows.append(
            {
                "po_no": po.order_no if po else None,
                "receipt_nos": ",".join(r.receipt_no for r in receipts),
                "invoice_code": invoice.invoice_code if invoice else None,
                "invoice_number": invoice.invoice_number if invoice else None,
                "payment_nos": ",".join(payment_nos),
                "match_status": match.status,
                "is_exception": bool(
                    match.status == "EXCEPTION_APPROVED"
                    or (ledger and ledger.is_exception)
                ),
                "is_prepay_unoffset": prepay_unoffset,
                "po_amount": match.po_amount,
                "receipt_qty": match.receipt_qty,
                "invoice_amount": match.invoice_amount,
                "paid_amount": paid,
                "open_amount": ledger.open_amount if ledger else None,
                "notes": ";".join(notes),
            }
        )
    return rows


def export_json(db: Session, tenant_id: int) -> str:
    rows = build_audit_rows(db, tenant_id)
    return json.dumps(
        {"tenant_id": tenant_id, "rows": rows, "count": len(rows)},
        ensure_ascii=False,
        default=str,
        indent=2,
    )


def export_csv(db: Session, tenant_id: int) -> str:
    rows = build_audit_rows(db, tenant_id)
    buffer = StringIO()
    fieldnames = [
        "po_no",
        "receipt_nos",
        "invoice_code",
        "invoice_number",
        "payment_nos",
        "match_status",
        "is_exception",
        "is_prepay_unoffset",
        "po_amount",
        "receipt_qty",
        "invoice_amount",
        "paid_amount",
        "open_amount",
        "notes",
    ]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        safe = {}
        for key, value in row.items():
            if isinstance(value, str) and value.lstrip().startswith(
                ("=", "+", "-", "@")
            ):
                safe[key] = "'" + value
            else:
                safe[key] = value
        writer.writerow(safe)
    return buffer.getvalue()
