"""供应商发票登记与唯一性校验。"""

from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.ap_three_way_match import ApVendorInvoice, ApVendorInvoiceLine
from app.models.user import User
from app.schemas.ap_three_way_match import ApVendorInvoiceCreate
from app.services.ap_three_way_match import config_service
from app.services.ap_three_way_match.constants import INVOICE_STATUS_DRAFT
from app.services.ap_three_way_match.numbers import next_no


def _money(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _line_amounts(line) -> tuple:
    qty = Decimal(str(line.quantity))
    price = Decimal(str(line.unit_price))
    rate = Decimal(str(line.tax_rate or 0))
    untaxed = line.amount_untaxed
    if untaxed is None:
        untaxed = _money(qty * price)
    else:
        untaxed = _money(untaxed)
    tax = line.tax_amount
    if tax is None:
        tax = _money(untaxed * rate / Decimal("100"))
    else:
        tax = _money(tax)
    total = line.amount_total
    if total is None:
        total = _money(untaxed + tax)
    else:
        total = _money(total)
    return untaxed, tax, total


def assert_invoice_unique(
    db: Session,
    tenant_id: int,
    invoice_code: str,
    invoice_number: str,
    exclude_id: int | None = None,
) -> None:
    cfg = config_service.get_or_create_config(db, tenant_id)
    if not cfg.require_unique_invoice:
        return
    q = db.query(ApVendorInvoice).filter(
        ApVendorInvoice.tenant_id == tenant_id,
        ApVendorInvoice.invoice_code == invoice_code,
        ApVendorInvoice.invoice_number == invoice_number,
    )
    if exclude_id:
        q = q.filter(ApVendorInvoice.id != exclude_id)
    if q.first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="同一租户下发票代码+发票号码已存在，禁止重复挂账",
        )


def create_invoice(
    db: Session, user: User, payload: ApVendorInvoiceCreate
) -> ApVendorInvoice:
    tenant_id = user.tenant_id
    assert_invoice_unique(
        db, tenant_id, payload.invoice_code, payload.invoice_number
    )
    invoice = ApVendorInvoice(
        tenant_id=tenant_id,
        invoice_no=next_no(db, ApVendorInvoice, tenant_id, "AVI", "invoice_no"),
        invoice_code=payload.invoice_code.strip(),
        invoice_number=payload.invoice_number.strip(),
        supplier_id=payload.supplier_id,
        purchase_order_id=payload.purchase_order_id,
        invoice_date=payload.invoice_date,
        currency=payload.currency or "CNY",
        tax_rate=payload.tax_rate,
        amount_untaxed=_money(payload.amount_untaxed),
        tax_amount=_money(payload.tax_amount),
        amount_total=_money(payload.amount_total),
        status=INVOICE_STATUS_DRAFT,
        is_prepayment=bool(payload.is_prepayment),
        remark=payload.remark,
        created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    for line in payload.lines:
        untaxed, tax, total = _line_amounts(line)
        db.add(
            ApVendorInvoiceLine(
                tenant_id=tenant_id,
                invoice_id=invoice.id,
                line_no=line.line_no,
                purchase_order_item_id=line.purchase_order_item_id,
                material_code=line.material_code,
                material_name=line.material_name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                tax_rate=line.tax_rate,
                amount_untaxed=untaxed,
                tax_amount=tax,
                amount_total=total,
            )
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="同一租户下发票代码+发票号码已存在，禁止重复挂账",
        ) from exc
    db.refresh(invoice)
    return get_invoice(db, tenant_id, invoice.id)


def get_invoice(db: Session, tenant_id: int, invoice_id: int) -> ApVendorInvoice:
    row = (
        db.query(ApVendorInvoice)
        .options(joinedload(ApVendorInvoice.lines))
        .filter(
            ApVendorInvoice.id == invoice_id,
            ApVendorInvoice.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="供应商发票不存在")
    return row


def list_invoices(
    db: Session,
    tenant_id: int,
    *,
    status_filter: str | None = None,
    offset: int = 0,
    limit: int = 20,
):
    q = db.query(ApVendorInvoice).filter(ApVendorInvoice.tenant_id == tenant_id)
    if status_filter:
        q = q.filter(ApVendorInvoice.status == status_filter)
    total = q.count()
    items = (
        q.options(joinedload(ApVendorInvoice.lines))
        .order_by(ApVendorInvoice.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total
