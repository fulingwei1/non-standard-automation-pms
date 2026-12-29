# -*- coding: utf-8 -*-
"""发出商品台账与存货盘点/函证闭环模型。

设计对照：ERPNext Delivery Note（发货离库未结转）与 Stock Reconciliation
（账面 vs 实盘差异入账）。本模块独立表空间，仅通过可选外键挂接项目/客户/机台。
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
from sqlalchemy.dialects.mysql import LONGTEXT

from app.models.base import Base, TimestampMixin


class ShippedGoodsLedger(Base, TimestampMixin):
    """发出商品全周期台账（已发货未终验设备）。"""

    __tablename__ = "sga_shipped_goods_ledgers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "ledger_no", name="uq_sga_ledger_no"),
        Index("ix_sga_ledger_status", "tenant_id", "status"),
        Index("ix_sga_ledger_overdue", "tenant_id", "overdue_level"),
        Index("ix_sga_ledger_customer", "tenant_id", "customer_id"),
        {"comment": "发出商品台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    ledger_no = Column(String(40), nullable=False, comment="台账编号")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=True, comment="机台ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")
    delivery_order_id = Column(
        Integer, ForeignKey("delivery_orders.id"), nullable=True, comment="发货单ID"
    )
    project_code = Column(String(40), nullable=True, comment="项目编码快照")
    machine_code = Column(String(40), nullable=True, comment="机台编码快照")
    equipment_name = Column(String(200), nullable=False, comment="设备名称")
    customer_name = Column(String(200), nullable=False, comment="客户名称")
    book_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="账面金额")
    status = Column(
        String(32),
        nullable=False,
        default="SHIPPED",
        comment="状态: SHIPPED/IN_TRANSIT/SITE_STORED/OVERDUE/FINAL_ACCEPTED/WRITTEN_OFF",
    )
    ship_date = Column(Date, nullable=False, comment="出厂发货日")
    receive_date = Column(Date, nullable=True, comment="物流签收日")
    site_address = Column(String(500), nullable=True, comment="客户现场厂区地址")
    site_keeper = Column(String(100), nullable=True, comment="现场保管人")
    site_days = Column(Integer, nullable=True, default=0, comment="现场存放天数")
    is_demo_loan = Column(Boolean, nullable=False, default=False, comment="是否借机/Demo试用")
    demo_due_date = Column(Date, nullable=True, comment="Demo约定收回/转销售日")
    demo_reminder_status = Column(
        String(32),
        nullable=True,
        default="NONE",
        comment="Demo提醒: NONE/RECALL_DUE/CONVERT_SALES",
    )
    overdue_level = Column(
        String(16),
        nullable=False,
        default="NONE",
        comment="超期级别: NONE/D90/D180/D365",
    )
    final_accept_date = Column(Date, nullable=True, comment="终验签收日")
    write_off_amount = Column(
        Numeric(14, 2), nullable=True, comment="核销转主营业务成本金额"
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")


class ConfirmationCampaign(Base, TimestampMixin):
    """IPO 期末发出商品函证活动（按资产负债表日）。"""

    __tablename__ = "sga_confirmation_campaigns"
    __table_args__ = (
        UniqueConstraint("tenant_id", "campaign_no", name="uq_sga_campaign_no"),
        Index("ix_sga_campaign_bs_date", "tenant_id", "balance_sheet_date"),
        {"comment": "发出商品函证活动"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    campaign_no = Column(String(40), nullable=False, comment="活动编号")
    title = Column(String(200), nullable=False, comment="活动标题")
    balance_sheet_date = Column(Date, nullable=False, comment="资产负债表日")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/ISSUED/CLOSED",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class ConfirmationLetter(Base, TimestampMixin):
    """客户函证任务明细。"""

    __tablename__ = "sga_confirmation_letters"
    __table_args__ = (
        UniqueConstraint("tenant_id", "letter_no", name="uq_sga_letter_no"),
        Index("ix_sga_letter_reply", "tenant_id", "reply_status"),
        Index("ix_sga_letter_campaign", "tenant_id", "campaign_id"),
        {"comment": "发出商品函证明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    campaign_id = Column(
        Integer,
        ForeignKey("sga_confirmation_campaigns.id"),
        nullable=False,
        comment="函证活动ID",
    )
    ledger_id = Column(
        Integer,
        ForeignKey("sga_shipped_goods_ledgers.id"),
        nullable=True,
        comment="关联台账ID",
    )
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True, comment="客户ID")
    customer_name = Column(String(200), nullable=False, comment="客户名称")
    letter_no = Column(String(40), nullable=False, comment="函证编号")
    send_date = Column(Date, nullable=True, comment="发函日期")
    reply_status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="回函状态: PENDING/MATCHED/MISMATCHED/NO_REPLY",
    )
    reply_date = Column(Date, nullable=True, comment="回函日期")
    book_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="账面金额")
    confirmed_amount = Column(Numeric(14, 2), nullable=True, comment="回函确认金额")
    alternative_evidence = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=True,
        comment="替代测试证据(签收单/铭牌照片/定位)",
    )
    mismatch_note = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=True,
        comment="不符差异说明",
    )


class SgaStockCountTask(Base, TimestampMixin):
    """存货/在产品定期与抽盘任务。"""

    __tablename__ = "sga_stock_count_tasks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "task_no", name="uq_sga_count_task_no"),
        Index("ix_sga_count_task_status", "tenant_id", "status"),
        {"comment": "存货盘点任务"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    task_no = Column(String(40), nullable=False, comment="盘点任务编号")
    title = Column(String(200), nullable=False, comment="任务标题")
    count_type = Column(
        String(24),
        nullable=False,
        default="FULL",
        comment="类型: FULL/SAMPLE/WIP/CUSTOMER_SITE",
    )
    count_date = Column(Date, nullable=False, comment="盘点日期")
    warehouse_name = Column(String(200), nullable=True, comment="仓库/现场名称")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/COUNTING/SUBMITTED/CLOSED",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class SgaStockCountLine(Base, TimestampMixin):
    """盘点明细行：账面 vs 实盘。"""

    __tablename__ = "sga_stock_count_lines"
    __table_args__ = (
        Index("ix_sga_count_line_task", "tenant_id", "task_id"),
        {"comment": "存货盘点明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    task_id = Column(
        Integer,
        ForeignKey("sga_stock_count_tasks.id"),
        nullable=False,
        comment="盘点任务ID",
    )
    material_code = Column(String(64), nullable=True, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料/在产品名称")
    location = Column(String(200), nullable=True, comment="库位/现场位置")
    book_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="账面数量")
    counted_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="实盘数量")
    unit_cost = Column(Numeric(14, 2), nullable=False, default=0, comment="单位成本")
    diff_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="差异数量")
    diff_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="差异金额")
    remark = Column(String(500), nullable=True, comment="行备注")


class SgaStockCountVariance(Base, TimestampMixin):
    """盘盈盘亏差异审批单。"""

    __tablename__ = "sga_stock_count_variances"
    __table_args__ = (
        UniqueConstraint("tenant_id", "variance_no", name="uq_sga_variance_no"),
        Index("ix_sga_variance_status", "tenant_id", "status"),
        {"comment": "盘点差异审批单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    task_id = Column(
        Integer,
        ForeignKey("sga_stock_count_tasks.id"),
        nullable=False,
        comment="盘点任务ID",
    )
    variance_no = Column(String(40), nullable=False, comment="差异单编号")
    total_diff_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="差异金额合计"
    )
    status = Column(
        String(32),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING_WAREHOUSE/PENDING_FINANCE/APPROVED/REJECTED",
    )
    warehouse_reviewer_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, comment="仓库/生产复核人"
    )
    finance_approver_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, comment="财务审批人"
    )
    warehouse_reviewed_at = Column(DateTime, nullable=True, comment="仓库复核时间")
    finance_approved_at = Column(DateTime, nullable=True, comment="财务审批时间")
    reject_reason = Column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="驳回原因"
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class SgaStockCountApprovalLog(Base, TimestampMixin):
    """差异审批留痕。"""

    __tablename__ = "sga_stock_count_approval_logs"
    __table_args__ = (
        Index("ix_sga_approval_log_variance", "tenant_id", "variance_id"),
        {"comment": "盘点差异审批留痕"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    variance_id = Column(
        Integer,
        ForeignKey("sga_stock_count_variances.id"),
        nullable=False,
        comment="差异单ID",
    )
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    action = Column(String(32), nullable=False, comment="动作")
    from_status = Column(String(32), nullable=True, comment="原状态")
    to_status = Column(String(32), nullable=False, comment="新状态")
    note = Column(String(600), nullable=True, default="", comment="说明")
