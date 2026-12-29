# -*- coding: utf-8 -*-
"""从已开票应收计算客户占用余额与逾期额（只读 Invoice/Contract）。"""

from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.sales import Contract, Invoice
from app.services.credit_aging_provision.amounts import ZERO, money


def unpaid_of(invoice: Invoice) -> Decimal:
    total = money(invoice.total_amount if invoice.total_amount is not None else invoice.amount)
    paid = money(invoice.paid_amount)
    remain = total - paid
    return remain if remain > ZERO else ZERO


def open_invoice_query(db: Session, tenant_id: int, customer_id: Optional[int] = None):
    """已开票且仍有收款状态的应收发票。"""
    q = (
        db.query(Invoice)
        .join(Contract, Invoice.contract_id == Contract.id)
        .filter(
            Invoice.tenant_id == tenant_id,
            Invoice.status == "ISSUED",
            Invoice.payment_status.in_(["PENDING", "PARTIAL", "OVERDUE"]),
        )
    )
    if customer_id is not None:
        q = q.filter(Contract.customer_id == customer_id)
    return q


def customer_ar_snapshot(
    db: Session,
    tenant_id: int,
    customer_id: int,
    as_of: Optional[date] = None,
) -> Dict:
    """返回客户已占应收、逾期金额及发票明细。"""
    today = as_of or date.today()
    invoices = open_invoice_query(db, tenant_id, customer_id).all()
    occupied = ZERO
    overdue = ZERO
    lines: List[Dict] = []
    for inv in invoices:
        unpaid = unpaid_of(inv)
        if unpaid <= ZERO:
            continue
        occupied += unpaid
        is_overdue = bool(inv.due_date and inv.due_date < today)
        if is_overdue:
            overdue += unpaid
        lines.append(
            {
                "invoice_id": inv.id,
                "invoice_code": inv.invoice_code,
                "unpaid_amount": unpaid,
                "issue_date": inv.issue_date,
                "due_date": inv.due_date,
                "is_overdue": is_overdue,
            }
        )
    return {
        "customer_id": customer_id,
        "occupied_ar": money(occupied),
        "overdue_amount": money(overdue),
        "invoices": lines,
    }


def list_open_ar_rows(
    db: Session,
    tenant_id: int,
    customer_id: Optional[int] = None,
) -> List[Dict]:
    """列出未结应收行（含客户）。"""
    q = open_invoice_query(db, tenant_id, customer_id)
    rows = []
    for inv in q.all():
        unpaid = unpaid_of(inv)
        if unpaid <= ZERO:
            continue
        contract = inv.contract
        rows.append(
            {
                "invoice": inv,
                "customer_id": contract.customer_id if contract else None,
                "unpaid_amount": unpaid,
            }
        )
    return rows
