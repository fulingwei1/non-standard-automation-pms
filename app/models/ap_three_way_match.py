"""采购三单匹配（PO-入库-发票-应付付款）独立模型。

设计对齐 Odoo Vendor Bills 3-way match / ERPNext Purchase Invoice：
以入库合格量为主、租户级金额容差、差异特批与预付冲销留痕。
"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class ApMatchConfig(Base, TimestampMixin):
    """租户级匹配容差与开关配置。"""

    __tablename__ = "ap_match_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    amount_tolerance_pct = Column(
        Numeric(8, 4), nullable=False, default=1, comment="金额/单价容差百分比，默认1%"
    )
    qty_tolerance = Column(
        Numeric(10, 4), nullable=False, default=0, comment="数量容差（绝对），默认0硬拦截"
    )
    block_without_receipt = Column(
        Boolean, nullable=False, default=True, comment="无入库禁止挂应付"
    )
    require_unique_invoice = Column(
        Boolean, nullable=False, default=True, comment="发票代码+号码租户内唯一"
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_ap_match_config_tenant"),
        {"comment": "三单匹配租户配置"},
    )


class ApVendorInvoice(Base, TimestampMixin):
    """供应商发票（应付侧，与销售 AR Invoice 隔离）。"""

    __tablename__ = "ap_vendor_invoices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    invoice_no = Column(String(50), nullable=False, comment="系统内部发票登记号")
    invoice_code = Column(String(50), nullable=False, comment="税务发票代码")
    invoice_number = Column(String(50), nullable=False, comment="税务发票号码")
    supplier_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商ID")
    purchase_order_id = Column(
        Integer, ForeignKey("purchase_orders.id"), nullable=True, comment="关联采购订单"
    )
    invoice_date = Column(Date, nullable=False, comment="开票日期")
    currency = Column(String(10), nullable=False, default="CNY", comment="币种")
    tax_rate = Column(Numeric(5, 2), nullable=False, default=13, comment="税率(%)")
    amount_untaxed = Column(Numeric(14, 2), nullable=False, default=0, comment="未税金额")
    tax_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="税额")
    amount_total = Column(Numeric(14, 2), nullable=False, default=0, comment="含税合计")
    status = Column(
        String(32),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING_MATCH/MATCHED/MISMATCH_BLOCKED/EXCEPTION_APPROVED/POSTED",
    )
    is_prepayment = Column(Boolean, nullable=False, default=False, comment="是否预付发票通道")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    lines = relationship(
        "ApVendorInvoiceLine", back_populates="invoice", cascade="all, delete-orphan"
    )
    match_records = relationship("ApMatchRecord", back_populates="invoice")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "invoice_code",
            "invoice_number",
            name="uq_ap_vendor_invoice_tax_no",
        ),
        UniqueConstraint("tenant_id", "invoice_no", name="uq_ap_vendor_invoice_no"),
        Index("idx_ap_vendor_invoice_supplier", "tenant_id", "supplier_id"),
        Index("idx_ap_vendor_invoice_status", "tenant_id", "status"),
        {"comment": "供应商发票登记表"},
    )


class ApVendorInvoiceLine(Base, TimestampMixin):
    """供应商发票明细行。"""

    __tablename__ = "ap_vendor_invoice_lines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    invoice_id = Column(
        Integer, ForeignKey("ap_vendor_invoices.id"), nullable=False, comment="发票ID"
    )
    line_no = Column(Integer, nullable=False, comment="行号")
    purchase_order_item_id = Column(
        Integer, ForeignKey("purchase_order_items.id"), comment="采购订单行"
    )
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    quantity = Column(Numeric(10, 4), nullable=False, comment="开票数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="开票单价")
    tax_rate = Column(Numeric(5, 2), nullable=False, default=13, comment="税率")
    amount_untaxed = Column(Numeric(14, 2), nullable=False, default=0, comment="未税金额")
    tax_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="税额")
    amount_total = Column(Numeric(14, 2), nullable=False, default=0, comment="含税金额")

    invoice = relationship("ApVendorInvoice", back_populates="lines")

    __table_args__ = (
        Index("idx_ap_invoice_line_invoice", "invoice_id"),
        {"comment": "供应商发票明细"},
    )


class ApMatchRecord(Base, TimestampMixin):
    """三单匹配主记录。"""

    __tablename__ = "ap_match_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    match_no = Column(String(50), nullable=False, comment="匹配单号")
    purchase_order_id = Column(
        Integer, ForeignKey("purchase_orders.id"), nullable=False, comment="采购订单ID"
    )
    invoice_id = Column(
        Integer, ForeignKey("ap_vendor_invoices.id"), nullable=False, comment="供应商发票ID"
    )
    supplier_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商ID")
    status = Column(
        String(32),
        nullable=False,
        default="PENDING",
        comment="PENDING/MATCHED/MISMATCH_BLOCKED/EXCEPTION_APPROVED",
    )
    po_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="PO含税金额")
    receipt_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="合格入库总量")
    invoice_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="开票总量")
    invoice_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="发票含税金额")
    qty_variance = Column(Numeric(14, 4), nullable=False, default=0, comment="数量差异")
    amount_variance = Column(Numeric(14, 2), nullable=False, default=0, comment="金额差异")
    amount_variance_pct = Column(Numeric(8, 4), nullable=False, default=0, comment="金额差异%")
    tolerance_pct = Column(Numeric(8, 4), nullable=False, default=1, comment="当时容差%")
    block_reasons = Column(Text, comment="阻断原因JSON列表")
    matched_at = Column(DateTime, comment="匹配完成时间")
    matched_by = Column(Integer, ForeignKey("users.id"), comment="匹配操作人")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    invoice = relationship("ApVendorInvoice", back_populates="match_records")
    variances = relationship(
        "ApMatchVariance", back_populates="match_record", cascade="all, delete-orphan"
    )
    exception = relationship(
        "ApExceptionApproval", back_populates="match_record", uselist=False
    )
    payable = relationship("ApPayableLedger", back_populates="match_record", uselist=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "match_no", name="uq_ap_match_no"),
        Index("idx_ap_match_status", "tenant_id", "status"),
        Index("idx_ap_match_po", "tenant_id", "purchase_order_id"),
        {"comment": "三单匹配主表"},
    )


class ApMatchVariance(Base, TimestampMixin):
    """行级/汇总差异明细。"""

    __tablename__ = "ap_match_variances"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    match_id = Column(
        Integer, ForeignKey("ap_match_records.id"), nullable=False, comment="匹配记录ID"
    )
    variance_type = Column(
        String(32),
        nullable=False,
        comment="QTY_OVER/PRICE_OVER/AMOUNT_OVER/NO_RECEIPT/SUPPLIER_MISMATCH/DUPLICATE",
    )
    material_code = Column(String(50), comment="物料编码")
    po_qty = Column(Numeric(10, 4), default=0)
    receipt_qty = Column(Numeric(10, 4), default=0)
    invoice_qty = Column(Numeric(10, 4), default=0)
    po_unit_price = Column(Numeric(12, 4), default=0)
    invoice_unit_price = Column(Numeric(12, 4), default=0)
    variance_qty = Column(Numeric(10, 4), default=0)
    variance_amount = Column(Numeric(14, 2), default=0)
    message = Column(String(500), nullable=False, comment="差异说明")

    match_record = relationship("ApMatchRecord", back_populates="variances")

    __table_args__ = (
        Index("idx_ap_match_variance_match", "match_id"),
        {"comment": "三单匹配差异明细"},
    )


class ApExceptionApproval(Base, TimestampMixin):
    """差异特批 / 预付特批留痕。"""

    __tablename__ = "ap_exception_approvals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    match_id = Column(
        Integer, ForeignKey("ap_match_records.id"), nullable=True, comment="匹配记录ID"
    )
    invoice_id = Column(
        Integer, ForeignKey("ap_vendor_invoices.id"), nullable=True, comment="发票ID"
    )
    exception_type = Column(
        String(32),
        nullable=False,
        comment="MISMATCH_OVERRIDE/PREPAYMENT_SPECIAL",
    )
    reason = Column(Text, nullable=False, comment="差异/特批原因")
    status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/REJECTED",
    )
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by = Column(Integer, ForeignKey("users.id"))
    approved_at = Column(DateTime)
    approval_note = Column(Text, comment="审批意见")
    prepay_offset_done = Column(
        Boolean, nullable=False, default=False, comment="预付后续冲销是否完成"
    )

    match_record = relationship("ApMatchRecord", back_populates="exception")

    __table_args__ = (
        Index("idx_ap_exception_status", "tenant_id", "status"),
        {"comment": "三单匹配特批记录"},
    )


class ApPayableLedger(Base, TimestampMixin):
    """应付账款台账。"""

    __tablename__ = "ap_payable_ledgers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    ledger_no = Column(String(50), nullable=False, comment="应付单号")
    match_id = Column(
        Integer, ForeignKey("ap_match_records.id"), nullable=True, comment="来源匹配单"
    )
    invoice_id = Column(
        Integer, ForeignKey("ap_vendor_invoices.id"), nullable=False, comment="发票ID"
    )
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id"), comment="采购订单")
    supplier_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商")
    original_amount = Column(Numeric(14, 2), nullable=False, comment="应付原币金额")
    paid_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="已付金额")
    open_amount = Column(Numeric(14, 2), nullable=False, comment="未付余额")
    prepay_offset_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="预付冲抵金额"
    )
    currency = Column(String(10), nullable=False, default="CNY")
    due_date = Column(Date, nullable=False, comment="到期日")
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/PARTIAL/PAID/VOID",
    )
    is_exception = Column(Boolean, nullable=False, default=False, comment="是否特批入账")
    posted_at = Column(DateTime, comment="入账时间")
    posted_by = Column(Integer, ForeignKey("users.id"))

    match_record = relationship("ApMatchRecord", back_populates="payable")
    allocations = relationship("ApPaymentAllocation", back_populates="ledger")

    __table_args__ = (
        UniqueConstraint("tenant_id", "ledger_no", name="uq_ap_payable_ledger_no"),
        UniqueConstraint("tenant_id", "invoice_id", name="uq_ap_payable_invoice"),
        Index("idx_ap_payable_due", "tenant_id", "due_date", "status"),
        Index("idx_ap_payable_supplier", "tenant_id", "supplier_id"),
        {"comment": "应付账款台账"},
    )


class ApPaymentRequest(Base, TimestampMixin):
    """付款申请。"""

    __tablename__ = "ap_payment_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    payment_no = Column(String(50), nullable=False, comment="付款申请单号")
    supplier_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商")
    request_amount = Column(Numeric(14, 2), nullable=False, comment="申请付款金额")
    paid_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="实付金额")
    currency = Column(String(10), nullable=False, default="CNY")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING_APPROVAL/APPROVED/PAID/REJECTED/CANCELLED",
    )
    payment_date = Column(Date, comment="计划/实际付款日")
    is_installment = Column(Boolean, nullable=False, default=False, comment="是否分期")
    remark = Column(Text)
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by = Column(Integer, ForeignKey("users.id"))
    approved_at = Column(DateTime)
    approval_note = Column(Text)

    allocations = relationship(
        "ApPaymentAllocation", back_populates="payment", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "payment_no", name="uq_ap_payment_no"),
        Index("idx_ap_payment_status", "tenant_id", "status"),
        {"comment": "应付付款申请"},
    )


class ApPaymentAllocation(Base, TimestampMixin):
    """付款核销 / 预付冲抵明细。"""

    __tablename__ = "ap_payment_allocations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    payment_id = Column(
        Integer, ForeignKey("ap_payment_requests.id"), nullable=False, comment="付款申请ID"
    )
    ledger_id = Column(
        Integer, ForeignKey("ap_payable_ledgers.id"), nullable=False, comment="应付台账ID"
    )
    allocate_amount = Column(Numeric(14, 2), nullable=False, comment="核销金额")
    is_prepay_offset = Column(Boolean, nullable=False, default=False, comment="是否预付冲抵")

    payment = relationship("ApPaymentRequest", back_populates="allocations")
    ledger = relationship("ApPayableLedger", back_populates="allocations")

    __table_args__ = (
        Index("idx_ap_alloc_payment", "payment_id"),
        Index("idx_ap_alloc_ledger", "ledger_id"),
        {"comment": "付款核销明细"},
    )
