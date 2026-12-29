# -*- coding: utf-8 -*-
"""
IPO 内控模块 4：经销商终端穿透核查 + 零配件/贸易业务收入确认与采销关联核对

对应整改项：ZG-069 / ZG-075 / ZG-076 / ZG-084
"""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class Distributor(Base, TimestampMixin):
    """经销商主数据与分级授信/返利政策（ZG-069）"""

    __tablename__ = "distributors"
    __table_args__ = (
        Index("idx_distributors_tenant_code", "tenant_id", "code"),
        Index("idx_distributors_tenant_active", "tenant_id", "is_active"),
        {"comment": "经销商主数据与授信返利政策"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    code = Column(String(50), nullable=False, comment="经销商编码")
    name = Column(String(200), nullable=False, comment="经销商名称")
    region = Column(String(100), nullable=True, comment="经销区域")
    mode = Column(String(20), nullable=False, default="BUYOUT", comment="模式：BUYOUT/AGENCY")
    credit_level = Column(String(20), nullable=True, comment="授信等级")
    credit_limit = Column(Numeric(14, 2), nullable=True, default=0, comment="授信额度")
    annual_target_amount = Column(Numeric(14, 2), nullable=True, default=0, comment="年度任务金额")
    rebate_rate = Column(Numeric(8, 4), nullable=True, default=0, comment="返利比例")
    return_policy = Column(Text, nullable=True, comment="退换货条款")
    is_related_party = Column(Boolean, nullable=False, default=False, comment="是否关联方")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    remark = Column(Text, nullable=True, comment="备注")

    sellthrough_reports = relationship(
        "DistributorSellthroughReport",
        back_populates="distributor",
        lazy="dynamic",
    )
    rebates = relationship(
        "DistributorRebate",
        back_populates="distributor",
        lazy="dynamic",
    )


class DistributorSellthroughReport(Base, TimestampMixin):
    """经销商终端穿透台账（ZG-069）"""

    __tablename__ = "distributor_sellthrough_reports"
    __table_args__ = (
        Index("idx_dst_tenant_distributor", "tenant_id", "distributor_id"),
        Index("idx_dst_tenant_period", "tenant_id", "period_year", "period_month"),
        {"comment": "经销商终端穿透台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    distributor_id = Column(
        Integer, ForeignKey("distributors.id"), nullable=False, comment="经销商ID"
    )
    period_year = Column(Integer, nullable=False, comment="期间年")
    period_month = Column(Integer, nullable=False, comment="期间月")
    ship_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="向经销商发货/签收金额")
    terminal_customer_name = Column(String(200), nullable=True, comment="终端客户名称")
    terminal_receipt_date = Column(Date, nullable=True, comment="终端签收日期")
    terminal_sales_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="终端实现销售金额"
    )
    ending_inventory_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="期末经销商库存余额"
    )
    return_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="退换货金额")
    sellthrough_rate = Column(Numeric(8, 4), nullable=True, comment="终端实现销售率")
    inventory_ratio = Column(Numeric(8, 4), nullable=True, comment="期末库存占比")
    is_quarter_end_push = Column(Boolean, nullable=False, default=False, comment="是否季度末压货")
    is_year_end_push = Column(Boolean, nullable=False, default=False, comment="是否年末压货")
    alert_level = Column(String(20), nullable=False, default="NONE", comment="预警级别")
    alert_reasons = Column(JSON, nullable=True, comment="预警原因列表")
    remark = Column(Text, nullable=True, comment="备注")

    distributor = relationship("Distributor", back_populates="sellthrough_reports")


class DistributorRebate(Base, TimestampMixin):
    """经销商返利计提台账（ZG-069）：返利冲减当期营业收入"""

    __tablename__ = "distributor_rebates"
    __table_args__ = (
        Index("idx_dr_tenant_distributor", "tenant_id", "distributor_id"),
        Index("idx_dr_tenant_period", "tenant_id", "period_year", "period_month"),
        {"comment": "经销商返利计提台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    distributor_id = Column(
        Integer, ForeignKey("distributors.id"), nullable=False, comment="经销商ID"
    )
    period_year = Column(Integer, nullable=False, comment="期间年")
    period_month = Column(Integer, nullable=False, comment="期间月")
    base_sales_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="计提基数销售额")
    rebate_rate = Column(Numeric(8, 4), nullable=False, default=0, comment="返利比例")
    rebate_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="返利金额")
    reduces_revenue = Column(
        Boolean, nullable=False, default=True, comment="是否冲减当期营业收入"
    )
    status = Column(String(20), nullable=False, default="ACCRUED", comment="状态")
    remark = Column(Text, nullable=True, comment="备注")

    distributor = relationship("Distributor", back_populates="rebates")


class SparePartSalesOrder(Base, TimestampMixin):
    """零配件独立销售单据链（ZG-075）"""

    __tablename__ = "spare_part_sales_orders"
    __table_args__ = (
        Index("idx_spso_tenant_order", "tenant_id", "order_no"),
        Index("idx_spso_tenant_status", "tenant_id", "revenue_status"),
        {"comment": "零配件销售收入确认单据"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    order_no = Column(String(50), nullable=False, comment="销售订单号")
    customer_name = Column(String(200), nullable=False, comment="客户名称")
    order_date = Column(Date, nullable=False, comment="订单日期")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="订单金额")
    sale_type = Column(
        String(30),
        nullable=False,
        default="PAID",
        comment="PAID=有偿销售 / WARRANTY_FREE=质保免费更换",
    )
    revenue_category = Column(
        String(50),
        nullable=True,
        comment="收入类别：MAIN/OTHER；免费件为空",
    )
    expense_category = Column(
        String(50),
        nullable=True,
        comment="费用类别：PROVISION/SELLING_EXPENSE；有偿为空",
    )
    outbound_no = Column(String(50), nullable=True, comment="出库单号")
    logistics_receipt_no = Column(String(50), nullable=True, comment="物流签收单号")
    customer_confirm_no = Column(String(50), nullable=True, comment="客户确认单号")
    has_logistics_receipt_attachment = Column(
        Boolean, nullable=False, default=False, comment="是否有物流签收附件"
    )
    has_customer_receipt_attachment = Column(
        Boolean, nullable=False, default=False, comment="是否有客户签收附件"
    )
    invoice_no = Column(String(50), nullable=True, comment="发票号")
    revenue_status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING/CONFIRMED/BLOCKED",
    )
    block_reason = Column(Text, nullable=True, comment="拦截原因")
    remark = Column(Text, nullable=True, comment="备注")


class TradeBusinessTransaction(Base, TimestampMixin):
    """贸易业务采销关联与总额/净额法判定（ZG-076 / ZG-084）"""

    __tablename__ = "trade_business_transactions"
    __table_args__ = (
        Index("idx_tbt_tenant_so", "tenant_id", "sales_order_no"),
        Index("idx_tbt_tenant_status", "tenant_id", "revenue_status"),
        {"comment": "贸易业务采销关联与核算口径判定"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    sales_order_no = Column(String(50), nullable=False, comment="贸易销售订单号")
    customer_name = Column(String(200), nullable=False, comment="客户名称")
    sales_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="销售金额")
    purchase_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="采购金额")
    linked_po_ids = Column(JSON, nullable=True, comment="关联采购订单ID列表")
    linked_receipt_nos = Column(JSON, nullable=True, comment="关联供应商入库单号")
    has_logistics_receipt = Column(
        Boolean, nullable=False, default=False, comment="是否有物流签收凭证"
    )
    gross_margin_rate = Column(Numeric(8, 4), nullable=True, comment="采销毛利率")
    # 新收入准则三项判定
    bears_inventory_risk = Column(
        Boolean, nullable=True, comment="是否承担存货风险"
    )
    has_pricing_power = Column(Boolean, nullable=True, comment="是否有自主定价权")
    bears_primary_obligation = Column(
        Boolean, nullable=True, comment="是否承担首要履约责任"
    )
    recommended_method = Column(
        String(20),
        nullable=True,
        comment="推荐核算口径：GROSS/NET",
    )
    finance_review_method = Column(
        String(20),
        nullable=True,
        comment="财务复核口径：GROSS/NET",
    )
    finance_review_conclusion = Column(Text, nullable=True, comment="财务复核结论")
    is_same_control = Column(
        Boolean, nullable=False, default=False, comment="是否同一控制下采销"
    )
    is_circular_trade = Column(
        Boolean, nullable=False, default=False, comment="是否空转无物流"
    )
    alert_level = Column(String(20), nullable=False, default="NONE", comment="预警级别")
    alert_reasons = Column(JSON, nullable=True, comment="预警原因列表")
    revenue_status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING/CONFIRMED/BLOCKED",
    )
    block_reason = Column(Text, nullable=True, comment="拦截原因")
    remark = Column(Text, nullable=True, comment="备注")
