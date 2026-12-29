# -*- coding: utf-8 -*-
"""
设备质保台账 / 有偿售后报价 / 易损件复购提醒模型。

复用既有 Machine / AfterSalesCostEntry / ServiceTicket，不另起平行孤岛。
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


class EquipmentWarrantyLedger(Base, TimestampMixin):
    """设备级质保台账（按终验日 + 合同质保期自动维护状态）。"""

    __tablename__ = "equipment_warranty_ledgers"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=False, comment="设备ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")

    final_acceptance_date = Column(Date, nullable=True, comment="终验日期")
    warranty_months = Column(Integer, nullable=False, default=12, comment="质保月数")
    warranty_start = Column(Date, nullable=False, comment="质保起算日")
    warranty_end = Column(Date, nullable=False, comment="质保到期日")
    status = Column(
        String(30),
        nullable=False,
        default="IN_WARRANTY",
        comment="IN_WARRANTY / EXPIRING_SOON / OUT_OF_WARRANTY",
    )
    days_to_expiry = Column(Integer, nullable=True, comment="距过保天数（负数为已过保）")
    source = Column(String(50), nullable=True, comment="起算来源")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    last_evaluated_at = Column(DateTime, nullable=True, comment="最近判定时间")
    remark = Column(Text, nullable=True, comment="备注")

    project = relationship("Project", foreign_keys=[project_id])
    machine = relationship("Machine", foreign_keys=[machine_id])
    customer = relationship("Customer", foreign_keys=[customer_id])

    __table_args__ = (
        UniqueConstraint("tenant_id", "machine_id", name="uq_eq_warranty_tenant_machine"),
        Index("ix_eq_warranty_tenant_status", "tenant_id", "status"),
        Index("ix_eq_warranty_tenant_end", "tenant_id", "warranty_end"),
        Index("ix_eq_warranty_project", "tenant_id", "project_id"),
        {"comment": "设备质保台账"},
    )


class AfterSalesPaidQuote(Base, TimestampMixin):
    """有偿售后 / 备件报价单（服务人天 + 差旅 + 备件售价/成本）。"""

    __tablename__ = "after_sales_paid_quotes"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    quote_no = Column(String(50), nullable=False, comment="报价单号")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=True, comment="设备ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")
    ticket_id = Column(Integer, ForeignKey("service_tickets.id"), nullable=True, comment="工单ID")
    field_service_id = Column(
        Integer, ForeignKey("after_sales_field_services.id"), nullable=True, comment="现场服务ID"
    )

    charge_boundary = Column(
        String(40),
        nullable=False,
        comment="WARRANTY_FREE / BILLABLE_OUT_OF_WARRANTY / BILLABLE_MISUSE_OR_CONSUMABLE",
    )
    title = Column(String(200), nullable=False, comment="标题")
    status = Column(String(20), nullable=False, default="DRAFT", comment="报价状态")
    payment_status = Column(String(20), nullable=False, default="UNPAID", comment="收款状态")

    service_days_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="服务人天售价合计")
    travel_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="差旅售价合计")
    spare_parts_sale_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="备件售价合计")
    spare_parts_cost_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="备件成本合计")
    total_sale_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="售价合计")
    total_cost_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="成本合计")
    gross_profit = Column(Numeric(14, 2), nullable=False, default=0, comment="毛利")
    gross_margin_pct = Column(Numeric(8, 4), nullable=False, default=0, comment="毛利率%")

    customer_confirmed_at = Column(DateTime, nullable=True, comment="客户确认时间")
    fulfilled_at = Column(DateTime, nullable=True, comment="完工/出库完成时间")
    paid_at = Column(DateTime, nullable=True, comment="收款完成时间")
    paid_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="已收金额")

    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    remark = Column(Text, nullable=True, comment="备注")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")

    lines = relationship(
        "AfterSalesPaidQuoteLine",
        back_populates="quote",
        cascade="all, delete-orphan",
    )
    project = relationship("Project", foreign_keys=[project_id])
    machine = relationship("Machine", foreign_keys=[machine_id])
    customer = relationship("Customer", foreign_keys=[customer_id])

    __table_args__ = (
        UniqueConstraint("tenant_id", "quote_no", name="uq_as_paid_quote_no"),
        Index("ix_as_paid_quote_tenant_status", "tenant_id", "status"),
        Index("ix_as_paid_quote_project", "tenant_id", "project_id"),
        Index("ix_as_paid_quote_customer", "tenant_id", "customer_id"),
        {"comment": "有偿售后备件报价单"},
    )


class AfterSalesPaidQuoteLine(Base, TimestampMixin):
    """有偿售后报价明细行。"""

    __tablename__ = "after_sales_paid_quote_lines"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    quote_id = Column(
        Integer, ForeignKey("after_sales_paid_quotes.id"), nullable=False, comment="报价单ID"
    )
    line_type = Column(
        String(30),
        nullable=False,
        comment="SERVICE_DAY / TRAVEL / SPARE_PART / OTHER",
    )
    item_code = Column(String(50), nullable=True, comment="物料/项目编码")
    item_name = Column(String(200), nullable=False, comment="名称")
    quantity = Column(Numeric(14, 4), nullable=False, default=1, comment="数量")
    unit = Column(String(20), nullable=True, default="EA", comment="单位")
    unit_sale_price = Column(Numeric(14, 2), nullable=False, default=0, comment="销售单价")
    unit_cost = Column(Numeric(14, 2), nullable=False, default=0, comment="成本单价")
    sale_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="销售金额")
    cost_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="成本金额")
    spare_part_id = Column(
        Integer, ForeignKey("after_sales_spare_parts.id"), nullable=True, comment="备件ID"
    )
    remark = Column(String(500), nullable=True, comment="备注")

    quote = relationship("AfterSalesPaidQuote", back_populates="lines")

    __table_args__ = (
        Index("ix_as_paid_quote_line_quote", "tenant_id", "quote_id"),
        {"comment": "有偿售后报价明细"},
    )


class MachineWearPart(Base, TimestampMixin):
    """交付设备易损件清单与建议更换周期。"""

    __tablename__ = "machine_wear_parts"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=False, comment="设备ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")

    part_code = Column(String(50), nullable=False, comment="易损件编码")
    part_name = Column(String(200), nullable=False, comment="易损件名称")
    part_category = Column(
        String(50),
        nullable=True,
        comment="类别：NOZZLE/BELT/SEAL/LIGHT/RAIL 等",
    )
    spec = Column(String(200), nullable=True, comment="规格型号")
    quantity_per_machine = Column(Integer, nullable=False, default=1, comment="单机数量")
    replace_cycle_days = Column(Integer, nullable=False, comment="建议更换周期(天)")
    last_replaced_at = Column(Date, nullable=True, comment="最近更换日")
    next_due_date = Column(Date, nullable=False, comment="下次建议更换日")
    unit_sale_price = Column(Numeric(14, 2), nullable=False, default=0, comment="建议售价")
    unit_cost = Column(Numeric(14, 2), nullable=False, default=0, comment="成本")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    remark = Column(Text, nullable=True, comment="备注")

    project = relationship("Project", foreign_keys=[project_id])
    machine = relationship("Machine", foreign_keys=[machine_id])
    customer = relationship("Customer", foreign_keys=[customer_id])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "machine_id", "part_code", name="uq_machine_wear_part_code"
        ),
        Index("ix_machine_wear_due", "tenant_id", "next_due_date"),
        Index("ix_machine_wear_machine", "tenant_id", "machine_id"),
        {"comment": "设备易损件清单"},
    )


class WearPartRepurchaseReminder(Base, TimestampMixin):
    """易损件到期前 30 天复购跟进提醒。"""

    __tablename__ = "wear_part_repurchase_reminders"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    wear_part_id = Column(
        Integer, ForeignKey("machine_wear_parts.id"), nullable=False, comment="易损件ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=False, comment="设备ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")

    due_date = Column(Date, nullable=False, comment="建议更换日")
    remind_date = Column(Date, nullable=False, comment="提醒日")
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="OPEN / FOLLOWED / CLOSED / CONVERTED",
    )
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True, comment="跟进人")
    followed_at = Column(DateTime, nullable=True, comment="跟进时间")
    converted_quote_id = Column(
        Integer, ForeignKey("after_sales_paid_quotes.id"), nullable=True, comment="转化报价单"
    )
    note = Column(Text, nullable=True, comment="跟进备注")

    wear_part = relationship("MachineWearPart", foreign_keys=[wear_part_id])
    project = relationship("Project", foreign_keys=[project_id])
    machine = relationship("Machine", foreign_keys=[machine_id])
    customer = relationship("Customer", foreign_keys=[customer_id])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "wear_part_id", "due_date", name="uq_wear_reminder_part_due"
        ),
        Index("ix_wear_reminder_status", "tenant_id", "status"),
        Index("ix_wear_reminder_remind", "tenant_id", "remind_date"),
        {"comment": "易损件复购提醒"},
    )
