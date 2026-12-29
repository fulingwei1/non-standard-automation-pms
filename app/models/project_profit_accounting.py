# -*- coding: utf-8 -*-
"""项目毛利润/净利润统一财务口径与质保预计负债台账。"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Text,
    Date,
    Boolean,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class WarrantyProvisionRateConfig(Base, TimestampMixin):
    """租户/项目类型的产品质量保证预计负债计提比例。"""

    __tablename__ = "warranty_provision_rate_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_type = Column(
        String(50),
        nullable=True,
        comment="项目类型；为空表示租户默认比例",
    )
    provision_rate = Column(
        Numeric(8, 4),
        nullable=False,
        default=2.0,
        comment="计提比例(%)，默认 2.0，建议区间 1.5-3",
    )
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    remark = Column(String(500), comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_type", name="uq_warranty_provision_rate_tenant_type"
        ),
        Index("ix_warranty_provision_rate_tenant", "tenant_id"),
        {"comment": "产品质量保证预计负债计提比例配置"},
    )


class WarrantyProvisionLedger(Base, TimestampMixin):
    """预计负债—产品质量保证 计提/冲减/转回台账。"""

    __tablename__ = "warranty_provision_ledgers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    entry_type = Column(
        String(20),
        nullable=False,
        comment="ACCRUAL=计提 UTILIZE=冲减 REVERSE=转回",
    )
    entry_date = Column(Date, nullable=False, comment="入账日期")
    amount = Column(Numeric(14, 2), nullable=False, comment="金额（正数）")
    balance_after = Column(
        Numeric(14, 2), nullable=False, default=0, comment="入账后余额"
    )
    provision_rate = Column(Numeric(8, 4), comment="计提时使用的比例(%)")
    revenue_base = Column(Numeric(14, 2), comment="计提基数（不含税收入）")
    source_type = Column(String(50), comment="来源类型")
    source_id = Column(Integer, comment="来源业务ID")
    source_no = Column(String(100), comment="来源单号")
    expense_id = Column(
        Integer,
        ForeignKey("project_post_acceptance_expenses.id"),
        comment="关联终验后费用ID",
    )
    remark = Column(Text, comment="备注/审计说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="操作人")

    project = relationship("Project")

    __table_args__ = (
        Index("ix_warranty_provision_project", "tenant_id", "project_id"),
        Index("ix_warranty_provision_type", "entry_type"),
        Index("ix_warranty_provision_date", "entry_date"),
        {"comment": "产品质量保证预计负债台账"},
    )


class ProjectPostAcceptanceExpense(Base, TimestampMixin):
    """终验截止日后期间费用（售后/质保，不计入主营业务成本）。"""

    __tablename__ = "project_post_acceptance_expenses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    expense_type = Column(
        String(50),
        nullable=False,
        comment="MATERIAL/LABOR/OUTSOURCING/TRAVEL/REPAIR/OTHER",
    )
    expense_category = Column(
        String(50),
        nullable=True,
        comment="AFTER_SALES/WARRANTY/SPARE_PARTS/FIELD_REPAIR",
    )
    accounting_treatment = Column(
        String(40),
        nullable=False,
        default="SELLING_EXPENSE",
        comment="SELLING_EXPENSE=销售费用-售后服务费 / WARRANTY_PROVISION=冲减预计负债",
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    tax_amount = Column(Numeric(12, 2), default=0, comment="税额")
    expense_date = Column(Date, nullable=False, comment="发生日期")
    cutoff_date = Column(Date, comment="终验截止日快照")
    source_module = Column(String(50), comment="来源模块")
    source_type = Column(String(50), comment="来源类型")
    source_id = Column(Integer, comment="来源业务ID")
    source_no = Column(String(100), comment="来源单号")
    description = Column(Text, comment="描述")
    provision_offset_amount = Column(
        Numeric(14, 2), default=0, comment="已冲减预计负债金额"
    )
    excess_selling_amount = Column(
        Numeric(14, 2), default=0, comment="超额计入销售费用金额"
    )
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    project = relationship("Project")

    __table_args__ = (
        Index("ix_post_acceptance_project", "tenant_id", "project_id"),
        Index("ix_post_acceptance_date", "expense_date"),
        Index("ix_post_acceptance_source", "source_type", "source_id"),
        {"comment": "终验后售后/质保期间费用"},
    )


class ProjectPeriodExpenseAllocation(Base, TimestampMixin):
    """项目分摊期间费用（管理/研发/财务等）。"""

    __tablename__ = "project_period_expense_allocations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    expense_class = Column(
        String(30),
        nullable=False,
        comment="ADMIN/RD/FINANCE/SELLING/TAX_SURCHARGE",
    )
    allocation_method = Column(
        String(30),
        nullable=False,
        default="MANUAL",
        comment="REVENUE/HOURS/LABOR/MANUAL",
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="分摊金额")
    allocation_period = Column(String(7), comment="分摊所属月 YYYY-MM")
    description = Column(Text, comment="说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    project = relationship("Project")

    __table_args__ = (
        Index("ix_period_alloc_project", "tenant_id", "project_id"),
        Index("ix_period_alloc_class", "expense_class"),
        {"comment": "项目期间费用分摊"},
    )


class AllocationSchemeSetting(Base, TimestampMixin):
    """租户年度默认三费分摊口径。"""

    __tablename__ = "allocation_scheme_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    fiscal_year = Column(Integer, nullable=False, comment="会计年度")
    default_scheme = Column(
        String(40),
        nullable=False,
        default="STANDARD_SCIENTIFIC",
        comment="STANDARD_SCIENTIFIC / SIMPLE_REVENUE",
    )
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最近变更人")
    remark = Column(String(500), comment="备注")

    __table_args__ = (
        UniqueConstraint("tenant_id", "fiscal_year", name="uq_allocation_scheme_tenant_year"),
        Index("ix_allocation_scheme_tenant", "tenant_id"),
        {"comment": "租户三费分摊默认口径"},
    )


class AllocationSchemeAuditLog(Base, TimestampMixin):
    """分摊口径变更审计（IPO 会计政策一贯性）。"""

    __tablename__ = "allocation_scheme_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    fiscal_year = Column(Integer, nullable=False, comment="会计年度")
    old_scheme = Column(String(40), nullable=True, comment="旧口径")
    new_scheme = Column(String(40), nullable=False, comment="新口径")
    change_reason = Column(Text, nullable=False, comment="变更原因")
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="变更人")
    changed_at = Column(Date, nullable=False, comment="变更日期")

    __table_args__ = (
        Index("ix_allocation_scheme_audit_tenant", "tenant_id", "fiscal_year"),
        {"comment": "三费分摊口径变更审计日志"},
    )


class CommonPeriodExpensePool(Base, TimestampMixin):
    """当期公共三费池（待按方案分摊到项目）。"""

    __tablename__ = "common_period_expense_pools"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="所属期 YYYY-MM 或 YYYY")
    expense_class = Column(
        String(30),
        nullable=False,
        comment="SELLING/ADMIN/FINANCE",
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="公共池金额")
    description = Column(Text, comment="说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "expense_class", name="uq_common_expense_pool"
        ),
        Index("ix_common_expense_pool_tenant", "tenant_id", "period"),
        {"comment": "公共销售/管理/财务费用池"},
    )


class ProjectProfitSnapshot(Base, TimestampMixin):
    """项目利润瀑布快照（IPO 核对底稿用）。"""

    __tablename__ = "project_profit_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    snapshot_date = Column(Date, nullable=False, comment="快照日期")
    revenue_ex_tax = Column(Numeric(14, 2), nullable=False, default=0, comment="不含税收入")
    revenue_basis = Column(String(40), comment="CONTRACT_NET/GROSS_DERIVED")
    tax_rate = Column(Numeric(8, 4), comment="适用税率(%)")
    cutoff_date = Column(Date, comment="终验截止日")
    cogs_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="主营业务成本")
    gross_profit = Column(Numeric(14, 2), nullable=False, default=0, comment="项目毛利润")
    gross_margin_rate = Column(Numeric(10, 4), nullable=False, default=0, comment="毛利率(%)")
    post_acceptance_expense = Column(
        Numeric(14, 2), nullable=False, default=0, comment="终验后售后/质保费用"
    )
    warranty_provision_net = Column(
        Numeric(14, 2), nullable=False, default=0, comment="预计负债净影响"
    )
    selling_expense = Column(Numeric(14, 2), nullable=False, default=0, comment="销售费用")
    allocated_period_expense = Column(
        Numeric(14, 2), nullable=False, default=0, comment="分摊期间费用"
    )
    tax_surcharge = Column(Numeric(14, 2), nullable=False, default=0, comment="税金及附加")
    net_profit = Column(Numeric(14, 2), nullable=False, default=0, comment="项目净利润")
    net_margin_rate = Column(Numeric(10, 4), nullable=False, default=0, comment="净利率(%)")
    detail_json = Column(Text, comment="瀑布明细 JSON")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    project = relationship("Project")

    __table_args__ = (
        Index("ix_profit_snapshot_project", "tenant_id", "project_id"),
        Index("ix_profit_snapshot_date", "snapshot_date"),
        {"comment": "项目利润瀑布快照"},
    )
