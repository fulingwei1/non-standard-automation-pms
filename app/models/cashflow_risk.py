# -*- coding: utf-8 -*-
"""收款节点资金占用测算与回款风控闭环模型。"""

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

from app.models.base import Base, TimestampMixin


class CfrTenantConfig(Base, TimestampMixin):
    """租户级资金占用/回款风控配置。"""

    __tablename__ = "cfr_tenant_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_cfr_tenant_config"),
        {"comment": "回款风控租户配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    annual_capital_cost_rate = Column(
        Numeric(8, 4), nullable=False, default=6, comment="年化资金成本率(%)"
    )
    net_margin_redline = Column(
        Numeric(8, 4), nullable=False, default=15, comment="扣息后净毛利红线(%)"
    )
    enable_special_ship = Column(
        Boolean, nullable=False, default=True, comment="是否允许带欠款特批发货"
    )
    warranty_remind_days = Column(
        Integer, nullable=False, default=30, comment="质保金到期提前提醒天数"
    )
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最近更新人")


class CfrCapitalOccupationSnapshot(Base, TimestampMixin):
    """付款方案资金占用测算快照（售前核价/合同评审可保存对比）。"""

    __tablename__ = "cfr_capital_occupation_snapshots"
    __table_args__ = (
        Index("ix_cfr_snap_tenant_project", "tenant_id", "project_id"),
        Index("ix_cfr_snap_tenant_quote", "tenant_id", "quote_id"),
        Index("ix_cfr_snap_tenant_created", "tenant_id", "created_at"),
        {"comment": "资金占用测算快照"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    quote_id = Column(Integer, ForeignKey("quotes.id"), comment="报价ID")
    contract_id = Column(Integer, ForeignKey("contracts.id"), comment="合同ID")
    scheme_name = Column(String(100), nullable=False, default="", comment="方案名称")
    payment_scheme = Column(String(40), nullable=False, default="", comment="付款比例串如3-3-3-1")
    input_json = Column(Text, nullable=False, default="{}", comment="测算输入JSON")
    result_json = Column(Text, nullable=False, default="{}", comment="测算结果JSON")
    peak_occupation = Column(Numeric(14, 2), nullable=False, default=0, comment="峰值垫资额")
    interest_cost = Column(Numeric(14, 2), nullable=False, default=0, comment="资金占用利息")
    gross_margin_before = Column(Numeric(8, 4), nullable=False, default=0, comment="扣息前毛利率%")
    net_margin_after = Column(Numeric(8, 4), nullable=False, default=0, comment="扣息后净毛利率%")
    risk_level = Column(String(20), nullable=False, default="GREEN", comment="风险等级")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")


class CfrSpecialShipApproval(Base, TimestampMixin):
    """带欠款特批发货审批（挂接发货单，兼容 delivery_orders.special_approval）。"""

    __tablename__ = "cfr_special_ship_approvals"
    __table_args__ = (
        Index("ix_cfr_special_ship_tenant_status", "tenant_id", "status"),
        Index("ix_cfr_special_ship_delivery", "tenant_id", "delivery_order_id"),
        {"comment": "带欠款特批发货审批"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    delivery_order_id = Column(
        Integer, ForeignKey("delivery_orders.id"), nullable=False, comment="发货单ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), comment="客户ID")
    request_no = Column(String(40), nullable=False, comment="特批单号")
    arrears_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="欠款金额")
    check_snapshot_json = Column(Text, nullable=False, default="{}", comment="校验快照JSON")
    justification = Column(String(1000), nullable=False, default="", comment="特批说明")
    status = Column(
        String(20), nullable=False, default="PENDING", comment="PENDING/APPROVED/REJECTED/CANCELLED"
    )
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="申请人")
    reviewer_id = Column(Integer, ForeignKey("users.id"), comment="审批人")
    reviewed_at = Column(DateTime, comment="审批时间")
    review_note = Column(String(1000), nullable=False, default="", comment="审批意见")
    approval_instance_id = Column(Integer, comment="统一审批实例ID（可选）")


class CfrCollectionFollowup(Base, TimestampMixin):
    """超期应收催收跟进台账（挂接收款计划节点，复用业务主数据）。"""

    __tablename__ = "cfr_collection_followups"
    __table_args__ = (
        Index("ix_cfr_followup_tenant_plan", "tenant_id", "payment_plan_id"),
        Index("ix_cfr_followup_tenant_next", "tenant_id", "next_follow_up_date"),
        Index("ix_cfr_followup_tenant_aging", "tenant_id", "aging_bucket"),
        {"comment": "回款催收跟进台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    payment_plan_id = Column(
        Integer, ForeignKey("project_payment_plans.id"), nullable=False, comment="收款计划ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    customer_id = Column(Integer, ForeignKey("customers.id"), comment="客户ID")
    invoice_id = Column(Integer, ForeignKey("invoices.id"), comment="关联发票")
    aging_bucket = Column(String(20), nullable=False, default="D1_30", comment="账龄分档")
    overdue_days = Column(Integer, nullable=False, default=0, comment="逾期天数")
    overdue_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="逾期金额")
    contact_name = Column(String(100), nullable=False, default="", comment="联系人")
    collection_method = Column(
        String(30), nullable=False, default="CALL", comment="催收方式 CALL/VISIT/LETTER/EMAIL/LEGAL"
    )
    promised_payment_date = Column(Date, comment="客户承诺回款日")
    next_follow_up_date = Column(Date, comment="下次跟进日")
    result_note = Column(Text, nullable=False, default="", comment="结果备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="登记人")
    cap_collection_id = Column(
        Integer, ForeignKey("cap_collection_records.id"), comment="同步到信用催收台账ID"
    )
