# -*- coding: utf-8 -*-
"""客户信用额度与应收账龄/坏账准备（独立模块表）。"""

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


class CapCreditProfile(Base, TimestampMixin):
    """客户信用授信档案（按租户+客户唯一）。"""

    __tablename__ = "cap_credit_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "customer_id", name="uq_cap_credit_profile"),
        Index("ix_cap_credit_tenant_grade", "tenant_id", "credit_grade"),
        {"comment": "客户信用授信档案"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    customer_id = Column(
        Integer, ForeignKey("customers.id"), nullable=False, comment="客户ID"
    )
    credit_grade = Column(String(20), nullable=False, default="B", comment="信用等级")
    credit_limit = Column(Numeric(14, 2), nullable=False, default=0, comment="授信总额度")
    account_period_days = Column(Integer, nullable=False, default=30, comment="账期天数")
    is_blacklisted = Column(Boolean, nullable=False, default=False, comment="是否黑名单")
    remark = Column(String(500), nullable=False, default="", comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最近更新人")


class CapOverrideRequest(Base, TimestampMixin):
    """超限/逾期/黑名单特批放行申请。"""

    __tablename__ = "cap_override_requests"
    __table_args__ = (
        Index("ix_cap_override_tenant_status", "tenant_id", "status"),
        {"comment": "信用超限特批申请"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    customer_id = Column(
        Integer, ForeignKey("customers.id"), nullable=False, comment="客户ID"
    )
    request_no = Column(String(40), nullable=False, comment="特批单号")
    reason_codes = Column(String(200), nullable=False, comment="拦截原因码逗号分隔")
    proposed_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="拟新增占用金额"
    )
    business_type = Column(String(40), nullable=False, default="CONTRACT", comment="业务类型")
    business_ref = Column(String(100), nullable=False, default="", comment="业务参考号")
    justification = Column(String(1000), nullable=False, default="", comment="特批说明")
    status = Column(String(20), nullable=False, default="PENDING", comment="状态")
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="申请人")
    reviewer_id = Column(Integer, ForeignKey("users.id"), comment="审批人")
    reviewed_at = Column(DateTime, comment="审批时间")
    review_note = Column(String(1000), nullable=False, default="", comment="审批意见")
    snapshot_json = Column(Text, nullable=False, default="{}", comment="申请时信用快照")


class CapAuditLog(Base, TimestampMixin):
    """信用与坏账模块审计日志。"""

    __tablename__ = "cap_audit_logs"
    __table_args__ = (
        Index("ix_cap_audit_tenant_action", "tenant_id", "action"),
        {"comment": "信用账龄坏账审计日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    action = Column(String(40), nullable=False, comment="动作")
    entity_type = Column(String(40), nullable=False, comment="实体类型")
    entity_id = Column(Integer, comment="实体ID")
    customer_id = Column(Integer, comment="客户ID")
    detail = Column(Text, nullable=False, default="", comment="详情")


class CapProvisionRate(Base, TimestampMixin):
    """组合计提比例配置（按租户+账龄段）。"""

    __tablename__ = "cap_provision_rates"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "aging_bucket", name="uq_cap_provision_rate_bucket"
        ),
        {"comment": "坏账组合计提比例"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    aging_bucket = Column(String(20), nullable=False, comment="账龄段")
    rate_pct = Column(Numeric(8, 4), nullable=False, default=0, comment="计提比例(%)")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="更新人")


class CapIndividualProvision(Base, TimestampMixin):
    """单项计提（涉诉/破产等，优先覆盖组合计提）。"""

    __tablename__ = "cap_individual_provisions"
    __table_args__ = (
        Index("ix_cap_indiv_tenant_customer", "tenant_id", "customer_id"),
        Index("ix_cap_indiv_tenant_active", "tenant_id", "is_active"),
        {"comment": "坏账单项计提"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    customer_id = Column(
        Integer, ForeignKey("customers.id"), nullable=False, comment="客户ID"
    )
    invoice_id = Column(Integer, ForeignKey("invoices.id"), comment="关联发票")
    reason = Column(String(40), nullable=False, comment="单项原因")
    provision_pct = Column(
        Numeric(8, 4), nullable=False, default=100, comment="计提比例(%)"
    )
    provision_amount = Column(
        Numeric(14, 2), comment="指定计提金额(优先于比例)"
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    note = Column(String(500), nullable=False, default="", comment="说明")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")


class CapProvisionWorksheet(Base, TimestampMixin):
    """会计期间坏账准备测算底稿。"""

    __tablename__ = "cap_provision_worksheets"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "version", name="uq_cap_worksheet_period_ver"
        ),
        Index("ix_cap_worksheet_tenant_period", "tenant_id", "period"),
        {"comment": "坏账准备测算底稿"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间YYYY-MM")
    version = Column(Integer, nullable=False, default=1, comment="版本号")
    as_of_date = Column(Date, nullable=False, comment="测算基准日")
    aging_basis = Column(
        String(20), nullable=False, default="ISSUE_DATE", comment="账龄基准"
    )
    status = Column(String(20), nullable=False, default="DRAFT", comment="状态")
    total_ar = Column(Numeric(14, 2), nullable=False, default=0, comment="应收合计")
    total_provision = Column(
        Numeric(14, 2), nullable=False, default=0, comment="准备合计"
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    note = Column(String(500), nullable=False, default="", comment="备注")


class CapProvisionWorksheetLine(Base, TimestampMixin):
    """坏账准备测算底稿明细行。"""

    __tablename__ = "cap_provision_worksheet_lines"
    __table_args__ = (
        Index("ix_cap_ws_line_worksheet", "worksheet_id"),
        {"comment": "坏账准备测算底稿明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    worksheet_id = Column(
        Integer,
        ForeignKey("cap_provision_worksheets.id"),
        nullable=False,
        comment="底稿ID",
    )
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), comment="发票ID")
    invoice_code = Column(String(30), nullable=False, default="")
    aging_bucket = Column(String(20), nullable=False, comment="账龄段")
    unpaid_amount = Column(Numeric(14, 2), nullable=False, default=0)
    portfolio_rate_pct = Column(Numeric(8, 4), nullable=False, default=0)
    portfolio_provision = Column(Numeric(14, 2), nullable=False, default=0)
    individual_provision = Column(Numeric(14, 2), nullable=False, default=0)
    final_provision = Column(Numeric(14, 2), nullable=False, default=0)
    provision_source = Column(
        String(20), nullable=False, default="PORTFOLIO", comment="PORTFOLIO/INDIVIDUAL"
    )
    basis_date = Column(Date, comment="账龄起算日")
    aging_days = Column(Integer, nullable=False, default=0)


class CapCollectionRecord(Base, TimestampMixin):
    """逾期催收函/催收记录台账。"""

    __tablename__ = "cap_collection_records"
    __table_args__ = (
        Index("ix_cap_collection_tenant_customer", "tenant_id", "customer_id"),
        Index("ix_cap_collection_tenant_date", "tenant_id", "action_date"),
        {"comment": "逾期催收记录台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    customer_id = Column(
        Integer, ForeignKey("customers.id"), nullable=False, comment="客户ID"
    )
    invoice_id = Column(Integer, ForeignKey("invoices.id"), comment="关联发票")
    action_type = Column(String(30), nullable=False, comment="催收动作类型")
    action_date = Column(Date, nullable=False, comment="催收日期")
    channel = Column(String(30), nullable=False, default="LETTER", comment="渠道")
    content = Column(Text, nullable=False, default="", comment="催收内容/函件摘要")
    overdue_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="当时逾期额")
    follow_up_date = Column(Date, comment="下次跟进日")
    result = Column(String(40), nullable=False, default="PENDING", comment="结果")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="登记人")
