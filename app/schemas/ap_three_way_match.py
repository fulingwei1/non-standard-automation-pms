"""采购三单匹配 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import TimestampSchema


class ApMatchConfigUpdate(BaseModel):
    amount_tolerance_pct: Optional[Decimal] = Field(default=None, ge=0, le=100)
    qty_tolerance: Optional[Decimal] = Field(default=None, ge=0)
    block_without_receipt: Optional[bool] = None
    require_unique_invoice: Optional[bool] = None
    is_active: Optional[bool] = None


class ApMatchConfigResponse(TimestampSchema):
    id: int
    tenant_id: int
    amount_tolerance_pct: Decimal
    qty_tolerance: Decimal
    block_without_receipt: bool
    require_unique_invoice: bool
    is_active: bool


class ApVendorInvoiceLineCreate(BaseModel):
    line_no: int = Field(ge=1)
    purchase_order_item_id: Optional[int] = None
    material_code: str = Field(min_length=1, max_length=50)
    material_name: str = Field(min_length=1, max_length=200)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(default=Decimal("13"), ge=0, le=100)
    amount_untaxed: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    amount_total: Optional[Decimal] = None


class ApVendorInvoiceCreate(BaseModel):
    invoice_code: str = Field(min_length=1, max_length=50)
    invoice_number: str = Field(min_length=1, max_length=50)
    supplier_id: int
    purchase_order_id: Optional[int] = None
    invoice_date: date
    currency: str = "CNY"
    tax_rate: Decimal = Field(default=Decimal("13"), ge=0, le=100)
    amount_untaxed: Decimal = Field(ge=0)
    tax_amount: Decimal = Field(ge=0)
    amount_total: Decimal = Field(gt=0)
    is_prepayment: bool = False
    remark: Optional[str] = None
    lines: List[ApVendorInvoiceLineCreate] = Field(default_factory=list)


class ApVendorInvoiceLineResponse(TimestampSchema):
    id: int
    invoice_id: int
    line_no: int
    purchase_order_item_id: Optional[int] = None
    material_code: str
    material_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    amount_untaxed: Decimal
    tax_amount: Decimal
    amount_total: Decimal


class ApVendorInvoiceResponse(TimestampSchema):
    id: int
    tenant_id: int
    invoice_no: str
    invoice_code: str
    invoice_number: str
    supplier_id: int
    purchase_order_id: Optional[int] = None
    invoice_date: date
    currency: str
    tax_rate: Decimal
    amount_untaxed: Decimal
    tax_amount: Decimal
    amount_total: Decimal
    status: str
    is_prepayment: bool
    remark: Optional[str] = None
    lines: List[ApVendorInvoiceLineResponse] = Field(default_factory=list)


class ApMatchRunRequest(BaseModel):
    invoice_id: int
    purchase_order_id: Optional[int] = None


class ApMatchVarianceResponse(TimestampSchema):
    id: int
    match_id: int
    variance_type: str
    material_code: Optional[str] = None
    po_qty: Optional[Decimal] = None
    receipt_qty: Optional[Decimal] = None
    invoice_qty: Optional[Decimal] = None
    po_unit_price: Optional[Decimal] = None
    invoice_unit_price: Optional[Decimal] = None
    variance_qty: Optional[Decimal] = None
    variance_amount: Optional[Decimal] = None
    message: str


class ApMatchRecordResponse(TimestampSchema):
    id: int
    tenant_id: int
    match_no: str
    purchase_order_id: int
    invoice_id: int
    supplier_id: int
    status: str
    po_amount: Decimal
    receipt_qty: Decimal
    invoice_qty: Decimal
    invoice_amount: Decimal
    qty_variance: Decimal
    amount_variance: Decimal
    amount_variance_pct: Decimal
    tolerance_pct: Decimal
    block_reasons: Optional[str] = None
    matched_at: Optional[datetime] = None
    variances: List[ApMatchVarianceResponse] = Field(default_factory=list)


class ApExceptionRequestCreate(BaseModel):
    match_id: Optional[int] = None
    invoice_id: Optional[int] = None
    exception_type: str = Field(description="MISMATCH_OVERRIDE or PREPAYMENT_SPECIAL")
    reason: str = Field(min_length=1, max_length=2000)


class ApExceptionDecision(BaseModel):
    approve: bool
    approval_note: Optional[str] = None


class ApExceptionApprovalResponse(TimestampSchema):
    id: int
    tenant_id: int
    match_id: Optional[int] = None
    invoice_id: Optional[int] = None
    exception_type: str
    reason: str
    status: str
    requested_by: int
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    approval_note: Optional[str] = None
    prepay_offset_done: bool


class ApPayableLedgerResponse(TimestampSchema):
    id: int
    tenant_id: int
    ledger_no: str
    match_id: Optional[int] = None
    invoice_id: int
    purchase_order_id: Optional[int] = None
    supplier_id: int
    original_amount: Decimal
    paid_amount: Decimal
    open_amount: Decimal
    prepay_offset_amount: Decimal
    currency: str
    due_date: date
    status: str
    is_exception: bool
    aging_bucket: Optional[str] = None
    days_overdue: Optional[int] = None


class ApPaymentAllocationCreate(BaseModel):
    ledger_id: int
    allocate_amount: Decimal = Field(gt=0)
    is_prepay_offset: bool = False


class ApPaymentRequestCreate(BaseModel):
    supplier_id: int
    request_amount: Decimal = Field(gt=0)
    currency: str = "CNY"
    payment_date: Optional[date] = None
    is_installment: bool = False
    remark: Optional[str] = None
    allocations: List[ApPaymentAllocationCreate] = Field(min_length=1)


class ApPaymentAllocationResponse(TimestampSchema):
    id: int
    payment_id: int
    ledger_id: int
    allocate_amount: Decimal
    is_prepay_offset: bool


class ApPaymentRequestResponse(TimestampSchema):
    id: int
    tenant_id: int
    payment_no: str
    supplier_id: int
    request_amount: Decimal
    paid_amount: Decimal
    currency: str
    status: str
    payment_date: Optional[date] = None
    is_installment: bool
    remark: Optional[str] = None
    allocations: List[ApPaymentAllocationResponse] = Field(default_factory=list)


class ApPaymentDecision(BaseModel):
    approve: bool
    approval_note: Optional[str] = None


class ApDashboardSummary(BaseModel):
    pending_match_invoices: int = 0
    blocked_exceptions: int = 0
    month_payable_total: Decimal = Decimal("0")
    overdue_payable_total: Decimal = Decimal("0")
    open_payable_total: Decimal = Decimal("0")


class ApAgingBucket(BaseModel):
    bucket: str
    count: int
    amount: Decimal


class ApAgingReport(BaseModel):
    as_of: date
    buckets: List[ApAgingBucket]


class ApAuditExportRow(BaseModel):
    po_no: Optional[str] = None
    receipt_nos: Optional[str] = None
    invoice_code: Optional[str] = None
    invoice_number: Optional[str] = None
    payment_nos: Optional[str] = None
    match_status: Optional[str] = None
    is_exception: bool = False
    is_prepay_unoffset: bool = False
    po_amount: Optional[Decimal] = None
    receipt_qty: Optional[Decimal] = None
    invoice_amount: Optional[Decimal] = None
    paid_amount: Optional[Decimal] = None
    open_amount: Optional[Decimal] = None
    notes: Optional[str] = None
