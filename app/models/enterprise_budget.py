# -*- coding: utf-8 -*-
"""公司级全面预算管理（Enterprise Budgeting）数据模型。

与项目级 ProjectBudget 完全独立，覆盖公司/部门/科目三级编制、
执行台账、调剂追加与不可变审计。
"""

from sqlalchemy import (
    Boolean,
    Column,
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


class EnterpriseBudgetPlan(Base, TimestampMixin):
    """预算编制版本（公司级或部门级）。"""

    __tablename__ = "enterprise_budget_plans"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    plan_no = Column(String(40), nullable=False, comment="编制单号")
    fiscal_year = Column(Integer, nullable=False, comment="财年")
    scope_level = Column(
        String(20),
        nullable=False,
        comment="编制范围：COMPANY/DEPARTMENT",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=True,
        comment="部门ID（公司级为空）",
    )
    department_name = Column(String(100), nullable=True, comment="部门名称快照")
    version_label = Column(String(20), nullable=False, default="V1", comment="版本标签")
    version_no = Column(Integer, nullable=False, default=1, comment="版本序号")
    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING_APPROVAL/ACTIVE/ARCHIVED",
    )
    title = Column(String(200), nullable=False, comment="编制标题")
    remark = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="编制人")
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="提交人")
    submitted_at = Column(DateTime, nullable=True, comment="提交时间")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    approval_note = Column(Text, nullable=True, comment="审批意见")

    lines = relationship(
        "EnterpriseBudgetLine",
        back_populates="plan",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "plan_no", name="uq_eb_plan_no"),
        Index("ix_eb_plan_tenant_year", "tenant_id", "fiscal_year"),
        Index("ix_eb_plan_status", "tenant_id", "status"),
        {"comment": "公司级全面预算编制版本"},
    )


class EnterpriseBudgetLine(Base, TimestampMixin):
    """预算科目行（含占用/实际/可用）。"""

    __tablename__ = "enterprise_budget_lines"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    plan_id = Column(
        Integer,
        ForeignKey("enterprise_budget_plans.id"),
        nullable=False,
        comment="编制版本ID",
    )
    account_pool = Column(
        String(30),
        nullable=False,
        comment="科目池：SALES_EXPENSE/RD_EXPENSE/ADMIN_EXPENSE/MFG_EXPENSE/CAPEX",
    )
    period_type = Column(
        String(10),
        nullable=False,
        comment="期间类型：YEAR/QUARTER/MONTH",
    )
    period_key = Column(
        String(20),
        nullable=False,
        comment="期间键：2026 / 2026-Q1 / 2026-01",
    )
    budget_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="预算额度")
    reserved_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="占用（冻结）")
    actual_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="实际入账")
    remark = Column(String(500), nullable=True, comment="备注")

    plan = relationship("EnterpriseBudgetPlan", back_populates="lines")
    reservations = relationship(
        "EnterpriseBudgetReservation",
        back_populates="line",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "account_pool",
            "period_type",
            "period_key",
            name="uq_eb_line_period",
        ),
        Index("ix_eb_line_tenant_pool", "tenant_id", "account_pool"),
        {"comment": "全面预算科目行"},
    )


class EnterpriseBudgetThreshold(Base, TimestampMixin):
    """租户级预算预警/硬控阈值。"""

    __tablename__ = "enterprise_budget_thresholds"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    yellow_pct = Column(Numeric(5, 2), nullable=False, default=80, comment="黄灯阈值%")
    red_pct = Column(Numeric(5, 2), nullable=False, default=100, comment="红灯阈值%")
    hard_block = Column(Boolean, nullable=False, default=True, comment="是否硬拦截")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_eb_threshold_tenant"),
        {"comment": "全面预算预警阈值"},
    )


class EnterpriseBudgetReservation(Base, TimestampMixin):
    """预算占用/核销台账。"""

    __tablename__ = "enterprise_budget_reservations"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    line_id = Column(
        Integer,
        ForeignKey("enterprise_budget_lines.id"),
        nullable=False,
        comment="科目行ID",
    )
    amount = Column(Numeric(14, 2), nullable=False, comment="金额")
    status = Column(
        String(20),
        nullable=False,
        default="RESERVED",
        comment="RESERVED/POSTED/RELEASED",
    )
    ref_type = Column(String(50), nullable=False, comment="业务引用类型")
    ref_id = Column(String(64), nullable=False, comment="业务引用ID")
    remark = Column(String(500), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    posted_at = Column(DateTime, nullable=True, comment="核销时间")
    released_at = Column(DateTime, nullable=True, comment="释放时间")

    line = relationship("EnterpriseBudgetLine", back_populates="reservations")

    __table_args__ = (
        Index("ix_eb_res_tenant_line", "tenant_id", "line_id"),
        Index("ix_eb_res_ref", "tenant_id", "ref_type", "ref_id"),
        {"comment": "全面预算占用核销台账"},
    )


class EnterpriseBudgetAdjustment(Base, TimestampMixin):
    """预算调剂/追加申请。"""

    __tablename__ = "enterprise_budget_adjustments"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    adjustment_no = Column(String(40), nullable=False, comment="申请单号")
    adjustment_type = Column(
        String(30),
        nullable=False,
        comment="CROSS_ACCOUNT/CROSS_DEPT/SUPPLEMENT",
    )
    fiscal_year = Column(Integer, nullable=False, comment="财年")
    from_line_id = Column(
        Integer,
        ForeignKey("enterprise_budget_lines.id"),
        nullable=True,
        comment="调出科目行（追加为空）",
    )
    to_line_id = Column(
        Integer,
        ForeignKey("enterprise_budget_lines.id"),
        nullable=False,
        comment="调入/追加科目行",
    )
    amount = Column(Numeric(14, 2), nullable=False, comment="调剂/追加金额")
    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING_APPROVAL/APPROVED/REJECTED",
    )
    reason = Column(Text, nullable=False, comment="申请原因")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="申请人")
    submitted_at = Column(DateTime, nullable=True, comment="提交时间")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    approval_note = Column(Text, nullable=True, comment="审批意见")

    __table_args__ = (
        UniqueConstraint("tenant_id", "adjustment_no", name="uq_eb_adj_no"),
        Index("ix_eb_adj_status", "tenant_id", "status"),
        {"comment": "全面预算调剂追加申请"},
    )


class EnterpriseBudgetAuditLog(Base):
    """不可变审计日志（无 updated_at）。"""

    __tablename__ = "enterprise_budget_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    action = Column(String(50), nullable=False, comment="动作")
    entity_type = Column(String(50), nullable=False, comment="实体类型")
    entity_id = Column(Integer, nullable=False, comment="实体ID")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    detail = Column(Text, nullable=True, comment="详情JSON")
    created_at = Column(DateTime, nullable=False, comment="创建时间")

    __table_args__ = (
        Index("ix_eb_audit_tenant_entity", "tenant_id", "entity_type", "entity_id"),
        Index("ix_eb_audit_created", "tenant_id", "created_at"),
        {"comment": "全面预算不可变审计日志"},
    )
