# -*- coding: utf-8 -*-
"""外协闭环：发料、质检入库与对账模型。"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class OutsourcingMaterialIssue(Base, TimestampMixin):
    """外协发料单。"""

    __tablename__ = "outsourcing_material_issues"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    issue_no = Column(String(50), unique=True, nullable=False, comment="发料单号")
    order_id = Column(
        Integer, ForeignKey("outsourcing_orders.id"), nullable=False, comment="外协订单ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    process_type = Column(String(30), comment="加工类型")
    issue_date = Column(Date, comment="发料日期")
    status = Column(String(20), default="DRAFT", comment="状态")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    items = relationship(
        "OutsourcingMaterialIssueItem",
        back_populates="issue",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_os_issue_tenant_status", "tenant_id", "status"),
        Index("idx_os_issue_vendor", "vendor_id"),
        Index("idx_os_issue_project", "project_id"),
        Index("idx_os_issue_order", "order_id"),
    )


class OutsourcingMaterialIssueItem(Base, TimestampMixin):
    """外协发料明细。"""

    __tablename__ = "outsourcing_material_issue_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    issue_id = Column(
        Integer,
        ForeignKey("outsourcing_material_issues.id"),
        nullable=False,
        comment="发料单ID",
    )
    item_no = Column(Integer, nullable=False, comment="行号")
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True, comment="物料ID")
    material_code = Column(String(50), comment="物料编码")
    material_name = Column(String(200), comment="物料名称")
    drawing_no = Column(String(100), comment="图号")
    part_no = Column(String(100), comment="零件号")
    unit = Column(String(20), default="件", comment="单位")
    quantity = Column(Numeric(14, 4), nullable=False, comment="发料数量")
    weight = Column(Numeric(14, 4), nullable=True, comment="重量")
    batch_no = Column(String(50), comment="批次号")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目归属")
    returned_qty = Column(Numeric(14, 4), default=0, comment="已退数量")
    consumed_qty = Column(Numeric(14, 4), default=0, comment="已核销消耗数量")
    balance_qty = Column(Numeric(14, 4), default=0, comment="在制余额")
    remark = Column(Text, comment="备注")

    issue = relationship("OutsourcingMaterialIssue", back_populates="items")

    __table_args__ = (
        Index("idx_os_issue_item_issue", "issue_id"),
        Index("idx_os_issue_item_project", "project_id"),
        Index("idx_os_issue_item_tenant", "tenant_id"),
    )


class OutsourcingQcInbound(Base, TimestampMixin):
    """外协质检入库单。"""

    __tablename__ = "outsourcing_qc_inbounds"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    inbound_no = Column(String(50), unique=True, nullable=False, comment="入库单号")
    order_id = Column(
        Integer, ForeignKey("outsourcing_orders.id"), nullable=False, comment="外协订单ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    issue_id = Column(
        Integer,
        ForeignKey("outsourcing_material_issues.id"),
        nullable=True,
        comment="关联发料单ID",
    )
    expected_return_date = Column(Date, comment="预计回厂日期")
    actual_return_date = Column(Date, comment="实际回厂日期")
    overdue_days = Column(Integer, default=0, comment="逾期天数")
    qualified_qty = Column(Numeric(14, 4), default=0, comment="合格数量")
    defective_qty = Column(Numeric(14, 4), default=0, comment="不良数量")
    rework_qty = Column(Numeric(14, 4), default=0, comment="返工数量")
    scrap_qty = Column(Numeric(14, 4), default=0, comment="报废数量")
    scrap_deduction = Column(Numeric(14, 2), default=0, comment="报废扣款")
    voucher_path = Column(String(500), comment="检验凭证路径")
    inspect_result = Column(String(20), comment="检验结果")
    status = Column(String(20), default="DRAFT", comment="状态")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    items = relationship(
        "OutsourcingQcInboundItem",
        back_populates="inbound",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_os_qc_tenant_status", "tenant_id", "status"),
        Index("idx_os_qc_vendor", "vendor_id"),
        Index("idx_os_qc_project", "project_id"),
        Index("idx_os_qc_order", "order_id"),
    )


class OutsourcingQcInboundItem(Base, TimestampMixin):
    """外协质检入库明细。"""

    __tablename__ = "outsourcing_qc_inbound_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    inbound_id = Column(
        Integer,
        ForeignKey("outsourcing_qc_inbounds.id"),
        nullable=False,
        comment="入库单ID",
    )
    issue_item_id = Column(
        Integer,
        ForeignKey("outsourcing_material_issue_items.id"),
        nullable=True,
        comment="关联发料明细ID",
    )
    drawing_no = Column(String(100), comment="图号")
    part_no = Column(String(100), comment="零件号")
    material_code = Column(String(50), comment="物料编码")
    material_name = Column(String(200), comment="物料名称")
    received_qty = Column(Numeric(14, 4), default=0, comment="收货数量")
    qualified_qty = Column(Numeric(14, 4), default=0, comment="合格数量")
    defective_qty = Column(Numeric(14, 4), default=0, comment="不良数量")
    rework_qty = Column(Numeric(14, 4), default=0, comment="返工数量")
    scrap_qty = Column(Numeric(14, 4), default=0, comment="报废数量")
    scrap_deduction = Column(Numeric(14, 2), default=0, comment="报废扣款")
    writeoff_qty = Column(Numeric(14, 4), default=0, comment="核销发料数量")

    inbound = relationship("OutsourcingQcInbound", back_populates="items")

    __table_args__ = (
        Index("idx_os_qc_item_inbound", "inbound_id"),
        Index("idx_os_qc_item_issue_item", "issue_item_id"),
        Index("idx_os_qc_item_tenant", "tenant_id"),
    )


class OutsourcingReconciliation(Base, TimestampMixin):
    """外协对账单。"""

    __tablename__ = "outsourcing_reconciliations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    statement_no = Column(String(50), unique=True, nullable=False, comment="对账单号")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, comment="项目ID")
    period_start = Column(Date, nullable=False, comment="账期开始")
    period_end = Column(Date, nullable=False, comment="账期结束")
    process_fee = Column(Numeric(14, 2), default=0, comment="加工费")
    defect_deduction = Column(Numeric(14, 2), default=0, comment="不良扣款")
    rush_fee = Column(Numeric(14, 2), default=0, comment="加急费")
    tax_rate = Column(Numeric(5, 2), default=13, comment="税率")
    tax_amount = Column(Numeric(14, 2), default=0, comment="税额")
    total_amount = Column(Numeric(14, 2), default=0, comment="合计金额")
    status = Column(String(20), default="DRAFT", comment="状态")
    locked_at = Column(DateTime, nullable=True, comment="锁定时间")
    confirmed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="确认人")
    confirmed_at = Column(DateTime, nullable=True, comment="确认时间")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    items = relationship(
        "OutsourcingReconciliationItem",
        back_populates="reconciliation",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_os_recon_tenant_status", "tenant_id", "status"),
        Index("idx_os_recon_vendor", "vendor_id"),
        Index("idx_os_recon_project", "project_id"),
    )


class OutsourcingReconciliationItem(Base, TimestampMixin):
    """外协对账明细。"""

    __tablename__ = "outsourcing_reconciliation_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    reconciliation_id = Column(
        Integer,
        ForeignKey("outsourcing_reconciliations.id"),
        nullable=False,
        comment="对账单ID",
    )
    order_id = Column(
        Integer, ForeignKey("outsourcing_orders.id"), nullable=True, comment="外协订单ID"
    )
    inbound_id = Column(
        Integer,
        ForeignKey("outsourcing_qc_inbounds.id"),
        nullable=True,
        comment="质检入库单ID",
    )
    description = Column(String(200), comment="摘要")
    process_fee = Column(Numeric(14, 2), default=0, comment="加工费")
    defect_deduction = Column(Numeric(14, 2), default=0, comment="不良扣款")
    rush_fee = Column(Numeric(14, 2), default=0, comment="加急费")
    tax_amount = Column(Numeric(14, 2), default=0, comment="税额")
    line_total = Column(Numeric(14, 2), default=0, comment="行合计")

    reconciliation = relationship("OutsourcingReconciliation", back_populates="items")

    __table_args__ = (
        Index("idx_os_recon_item_recon", "reconciliation_id"),
        Index("idx_os_recon_item_order", "order_id"),
        Index("idx_os_recon_item_tenant", "tenant_id"),
    )
