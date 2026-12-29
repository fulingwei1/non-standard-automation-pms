# -*- coding: utf-8 -*-
"""
研发立项结题、知识产权与加计扣除辅助账模型（rd_tax_ledger）

独立命名空间，面向北交所 IPO / 高新技术企业研发费用真实性核查：
立项→阶段评审→结题闭环、专职研发工时占比、知识产权映射、
国税总局《研发支出辅助账（2021版）》六大类归集与导出。
"""

from sqlalchemy import (
    JSON,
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


class RdTaxConfig(Base, TimestampMixin):
    """租户级研发加计扣除辅助账配置（专职阈值等）。"""

    __tablename__ = "rd_tax_configs"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    full_time_ratio_threshold = Column(
        Numeric(5, 2),
        nullable=False,
        default=50,
        comment="专职研发工时占比阈值（%），默认50",
    )
    other_expense_cap_ratio = Column(
        Numeric(5, 2),
        nullable=False,
        default=10,
        comment="其他相关费用占前五类合计上限（%），默认10",
    )
    is_active = Column(Boolean, default=True, comment="是否启用")
    remark = Column(String(500), comment="备注")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_rd_tax_config_tenant"),
        Index("idx_rd_tax_config_tenant", "tenant_id"),
        {"comment": "研发加计扣除辅助账租户配置"},
    )


class RdTaxProject(Base, TimestampMixin):
    """研发立项书（独立于现有 rd_project，专用于税务辅助账闭环）。"""

    __tablename__ = "rd_tax_projects"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    initiation_no = Column(String(50), nullable=False, comment="立项编号")
    project_name = Column(String(200), nullable=False, comment="研发项目名称")
    research_goal = Column(Text, comment="研发目标")
    research_content = Column(Text, comment="研发内容")
    budget_amount = Column(Numeric(14, 2), default=0, comment="预算金额")
    planned_start_date = Column(Date, nullable=False, comment="计划开始日期")
    planned_end_date = Column(Date, nullable=False, comment="计划结束日期")
    actual_start_date = Column(Date, comment="实际开始日期")
    actual_end_date = Column(Date, comment="实际结束日期")
    project_manager_id = Column(Integer, ForeignKey("users.id"), comment="负责人用户ID")
    project_manager_name = Column(String(50), comment="负责人姓名")
    approval_status = Column(
        String(20),
        default="PENDING",
        comment="审批状态：PENDING/APPROVED/REJECTED",
    )
    approval_comment = Column(Text, comment="审批意见")
    approved_at = Column(DateTime, comment="审批通过时间")
    status = Column(
        String(20),
        default="DRAFT",
        comment="状态：DRAFT/PENDING_APPROVAL/APPROVED/IN_PROGRESS/CLOSED/TERMINATED",
    )
    closure_result = Column(Text, comment="结题成果说明")
    closure_failure_reason = Column(Text, comment="失败/终止说明")
    closed_at = Column(DateTime, comment="结题归档时间")
    is_active = Column(Boolean, default=True, comment="是否有效")

    milestones = relationship(
        "RdTaxMilestoneReview",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    expenses = relationship(
        "RdTaxExpenseEntry",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    ip_assets = relationship(
        "RdTaxIpAsset",
        back_populates="project",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "initiation_no", name="uq_rd_tax_project_no"),
        Index("idx_rd_tax_project_tenant", "tenant_id"),
        Index("idx_rd_tax_project_status", "tenant_id", "status"),
        {"comment": "研发税务辅助账立项主表"},
    )


class RdTaxMilestoneReview(Base, TimestampMixin):
    """阶段里程碑评审记录（方案/样机/测试）。"""

    __tablename__ = "rd_tax_milestone_reviews"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer,
        ForeignKey("rd_tax_projects.id"),
        nullable=False,
        comment="立项项目ID",
    )
    review_type = Column(
        String(20),
        nullable=False,
        comment="评审类型：SCHEME/PROTOTYPE/TEST",
    )
    review_date = Column(Date, nullable=False, comment="评审日期")
    conclusion = Column(
        String(20),
        nullable=False,
        comment="结论：PASS/CONDITIONAL/FAIL",
    )
    summary = Column(Text, comment="评审摘要")
    attachment_list = Column(JSON, comment="附件清单 JSON 数组")
    reviewer_name = Column(String(100), comment="评审人")

    project = relationship("RdTaxProject", back_populates="milestones")

    __table_args__ = (
        Index("idx_rd_tax_milestone_project", "tenant_id", "project_id"),
        {"comment": "研发阶段里程碑评审记录"},
    )


class RdTaxPersonnelHours(Base, TimestampMixin):
    """研发人员年度/月度工时占比核算。"""

    __tablename__ = "rd_tax_personnel_hours"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="人员用户ID")
    employee_name = Column(String(50), nullable=False, comment="姓名")
    year = Column(Integer, nullable=False, comment="年度")
    month = Column(
        Integer,
        nullable=False,
        default=0,
        comment="月份 1-12；0 表示年度汇总",
    )
    rd_hours = Column(Numeric(10, 2), nullable=False, default=0, comment="研发工时")
    total_hours = Column(Numeric(10, 2), nullable=False, default=0, comment="总工时")
    rd_ratio = Column(Numeric(5, 2), nullable=False, default=0, comment="研发工时占比(%)")
    is_full_time = Column(Boolean, default=False, comment="是否专职研发")
    mix_warning = Column(Boolean, default=False, comment="生产混同预警")
    warning_reason = Column(String(500), comment="预警原因")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "year",
            "month",
            name="uq_rd_tax_personnel_period",
        ),
        Index("idx_rd_tax_personnel_tenant_year", "tenant_id", "year"),
        Index("idx_rd_tax_personnel_full_time", "tenant_id", "is_full_time"),
        {"comment": "研发人员工时占比核算表"},
    )


class RdTaxIpAsset(Base, TimestampMixin):
    """知识产权台账（发明/实用新型/外观/软著）与核心技术映射。"""

    __tablename__ = "rd_tax_ip_assets"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    ip_type = Column(
        String(20),
        nullable=False,
        comment="类型：INVENTION/UTILITY/DESIGN/SOFTWARE",
    )
    title = Column(String(200), nullable=False, comment="名称")
    application_no = Column(String(100), comment="申请号")
    grant_no = Column(String(100), comment="授权号/登记号")
    application_date = Column(Date, comment="申请日")
    grant_date = Column(Date, comment="授权日/登记日")
    inventors = Column(String(500), comment="发明人/创作人")
    legal_status = Column(
        String(30),
        default="PENDING",
        comment="法律状态：PENDING/GRANTED/REJECTED/EXPIRED/ABANDONED",
    )
    project_id = Column(
        Integer,
        ForeignKey("rd_tax_projects.id"),
        nullable=True,
        comment="关联研发立项项目ID",
    )
    linked_product = Column(String(200), comment="关联销售产品")
    linked_contract_no = Column(String(100), comment="关联合同编号")
    core_tech_revenue = Column(
        Numeric(14, 2),
        default=0,
        comment="核心技术相关收入金额（参考）",
    )
    is_core_technology = Column(Boolean, default=False, comment="是否核心技术")
    remark = Column(Text, comment="备注")
    is_active = Column(Boolean, default=True, comment="是否有效")

    project = relationship("RdTaxProject", back_populates="ip_assets")

    __table_args__ = (
        Index("idx_rd_tax_ip_tenant", "tenant_id"),
        Index("idx_rd_tax_ip_type", "tenant_id", "ip_type"),
        Index("idx_rd_tax_ip_project", "tenant_id", "project_id"),
        {"comment": "知识产权与核心技术映射台账"},
    )


class RdTaxExpenseEntry(Base, TimestampMixin):
    """研发支出辅助账明细（2021版六大类）。"""

    __tablename__ = "rd_tax_expense_entries"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer,
        ForeignKey("rd_tax_projects.id"),
        nullable=False,
        comment="立项项目ID",
    )
    fiscal_year = Column(Integer, nullable=False, comment="所属年度")
    expense_date = Column(Date, nullable=False, comment="费用发生日期")
    category = Column(
        String(30),
        nullable=False,
        comment=(
            "费用大类：PERSONNEL/DIRECT_INPUT/DEPRECIATION/"
            "INTANGIBLE_AMORT/DESIGN/OTHER"
        ),
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="费用金额")
    deductible_amount = Column(
        Numeric(14, 2),
        nullable=False,
        default=0,
        comment="可加计扣除金额",
    )
    description = Column(String(500), comment="费用说明")
    voucher_no = Column(String(100), comment="凭证号")
    is_active = Column(Boolean, default=True, comment="是否有效")

    project = relationship("RdTaxProject", back_populates="expenses")

    __table_args__ = (
        Index("idx_rd_tax_expense_project", "tenant_id", "project_id"),
        Index("idx_rd_tax_expense_year", "tenant_id", "fiscal_year"),
        Index("idx_rd_tax_expense_category", "tenant_id", "category"),
        {"comment": "研发支出辅助账明细（六大类）"},
    )


__all__ = [
    "RdTaxConfig",
    "RdTaxProject",
    "RdTaxMilestoneReview",
    "RdTaxPersonnelHours",
    "RdTaxIpAsset",
    "RdTaxExpenseEntry",
]
