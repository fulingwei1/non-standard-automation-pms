# -*- coding: utf-8 -*-
"""标准模块复用激励：积分规则与贡献台账（Phase 3 M5）。"""

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.models.base import Base, TimestampMixin

INCENTIVE_SCORE_TYPES = ["PUBLISH", "CROSS_PROJECT_REUSE", "QUALITY_DEDUCT"]
DEFAULT_PUBLISH_POINTS = 50
DEFAULT_REUSE_POINTS = 10
DEFAULT_QUALITY_DEDUCT_HIGH = -30
DEFAULT_QUALITY_DEDUCT_CRITICAL = -50
DEFAULT_HIGH_REUSE_THRESHOLD = Decimal("0.40")


class ModuleIncentiveRule(Base, TimestampMixin):
    """租户级复用激励积分规则（权重可配置，有合理默认值）。"""

    __tablename__ = "module_incentive_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    publish_points = Column(
        Numeric(10, 2),
        nullable=False,
        default=DEFAULT_PUBLISH_POINTS,
        comment="沉淀发布分",
    )
    cross_project_reuse_points = Column(
        Numeric(10, 2),
        nullable=False,
        default=DEFAULT_REUSE_POINTS,
        comment="跨项目复用分",
    )
    quality_deduct_high = Column(
        Numeric(10, 2),
        nullable=False,
        default=DEFAULT_QUALITY_DEDUCT_HIGH,
        comment="高严重度质量扣分",
    )
    quality_deduct_critical = Column(
        Numeric(10, 2),
        nullable=False,
        default=DEFAULT_QUALITY_DEDUCT_CRITICAL,
        comment="致命/批量返工扣分",
    )
    high_reuse_threshold = Column(
        Numeric(5, 4),
        nullable=False,
        default=DEFAULT_HIGH_REUSE_THRESHOLD,
        comment="高复用项目阈值(0-1)",
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_mir_tenant"),
        Index("ix_mir_tenant_active", "tenant_id", "is_active"),
        {"sqlite_autoincrement": True},
    )


class ModuleContributionLedger(Base, TimestampMixin):
    """工程师复用贡献积分台账（可审计流水，防同项目重复刷分）。"""

    __tablename__ = "module_contribution_ledgers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    engineer_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, comment="工程师用户ID"
    )
    score_type = Column(
        String(40), nullable=False, comment="PUBLISH/CROSS_PROJECT_REUSE/QUALITY_DEDUCT"
    )
    points = Column(Numeric(10, 2), nullable=False, comment="得分或扣分")
    module_id = Column(
        Integer, ForeignKey("ai_standard_modules.id"), nullable=True, comment="关联模块"
    )
    module_version_id = Column(
        Integer, ForeignKey("ai_module_versions.id"), nullable=True, comment="关联模块版本"
    )
    source_project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, comment="来源项目（复用场景）"
    )
    source_ref_type = Column(
        String(40), nullable=True, comment="来源单据类型 VERSION/USAGE/ISSUE_LINK/ECN"
    )
    source_ref_id = Column(Integer, nullable=True, comment="来源单据ID")
    dedupe_key = Column(String(160), nullable=False, comment="防刷分唯一键")
    period_year = Column(Integer, nullable=False, comment="归属年")
    period_month = Column(Integer, nullable=False, comment="归属月 1-12")
    period_quarter = Column(Integer, nullable=False, comment="归属季 1-4")
    remark = Column(Text, nullable=True, comment="备注说明")

    __table_args__ = (
        UniqueConstraint("tenant_id", "dedupe_key", name="uq_mcl_tenant_dedupe"),
        Index("ix_mcl_tenant_engineer", "tenant_id", "engineer_id"),
        Index("ix_mcl_tenant_period", "tenant_id", "period_year", "period_month"),
        Index("ix_mcl_tenant_score_type", "tenant_id", "score_type"),
        Index("ix_mcl_module", "module_id"),
        {"sqlite_autoincrement": True},
    )
