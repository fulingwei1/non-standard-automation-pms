# -*- coding: utf-8 -*-
"""强制分布规则与校准会记录。"""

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


class ForcedDistributionRule(Base, TimestampMixin):
    """强制分布比例规则（公司/部门/周期）。

    等级使用 S/A/B/C/D；比例为百分比上下限。
    small_team_threshold：人数 < 阈值时豁免强制分布。
    """

    __tablename__ = "forced_distribution_rules"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "scope_type",
            "scope_id",
            "period",
            name="uq_forced_dist_rule_scope_period",
        ),
        Index("idx_forced_dist_tenant", "tenant_id"),
        {"comment": "强制分布比例规则"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    # COMPANY / DEPARTMENT
    scope_type = Column(String(20), nullable=False, default="COMPANY", comment="作用范围类型")
    scope_id = Column(Integer, comment="部门ID；公司级为空")
    period = Column(String(20), nullable=False, comment="考核周期 YYYY 或 YYYY-Qn")
    period_type = Column(String(20), nullable=False, default="YEARLY", comment="周期类型")

    # 各等级比例上下限（百分比）
    s_min = Column(Numeric(5, 2), default=0)
    s_max = Column(Numeric(5, 2), default=10)
    a_min = Column(Numeric(5, 2), default=10)
    a_max = Column(Numeric(5, 2), default=30)
    b_min = Column(Numeric(5, 2), default=40)
    b_max = Column(Numeric(5, 2), default=70)
    c_min = Column(Numeric(5, 2), default=5)
    c_max = Column(Numeric(5, 2), default=20)
    d_min = Column(Numeric(5, 2), default=0)
    d_max = Column(Numeric(5, 2), default=10)

    small_team_threshold = Column(
        Integer, nullable=False, default=5, comment="小团队豁免人数阈值（小于此值不强制）"
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")


class CalibrationSession(Base, TimestampMixin):
    """校准会记录。"""

    __tablename__ = "calibration_sessions"
    __table_args__ = (
        Index("idx_calib_session_period", "period"),
        Index("idx_calib_session_tenant", "tenant_id"),
        {"comment": "绩效校准会记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    title = Column(String(200), nullable=False, comment="校准会标题")
    period = Column(String(20), nullable=False, comment="考核周期")
    scope_type = Column(String(20), nullable=False, default="COMPANY", comment="范围类型")
    scope_id = Column(Integer, comment="部门ID")
    rule_id = Column(Integer, ForeignKey("forced_distribution_rules.id"), comment="关联规则")

    # DRAFT / IN_PROGRESS / CONFIRMED / PUBLISHED / CANCELLED
    status = Column(String(20), nullable=False, default="DRAFT", comment="状态")
    meeting_at = Column(DateTime, comment="会议时间")
    facilitator_id = Column(Integer, ForeignKey("users.id"), comment="主持人")
    participants = Column(Text, comment="参会人 JSON")
    notes = Column(Text, comment="会议纪要")

    # 发布前分布快照 JSON：{"S": n, "A": n, ...}
    distribution_snapshot = Column(Text, comment="当前分布快照 JSON")
    # 超标预警 JSON
    warning_snapshot = Column(Text, comment="超标预警快照 JSON")

    # 特批放行
    executive_override = Column(Boolean, nullable=False, default=False, comment="高管特批放行")
    override_reason = Column(Text, comment="特批原因")
    override_by = Column(Integer, ForeignKey("users.id"), comment="特批人")
    override_at = Column(DateTime, comment="特批时间")

    confirmed_by = Column(Integer, ForeignKey("users.id"), comment="确认人")
    confirmed_at = Column(DateTime, comment="确认时间")
    published_by = Column(Integer, ForeignKey("users.id"), comment="发布人")
    published_at = Column(DateTime, comment="发布时间")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    adjustments = relationship(
        "CalibrationAdjustment",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    rule = relationship("ForcedDistributionRule")


class CalibrationAdjustment(Base, TimestampMixin):
    """校准会批量调档记录（留痕）。"""

    __tablename__ = "calibration_adjustments"
    __table_args__ = (
        Index("idx_calib_adj_session", "session_id"),
        Index("idx_calib_adj_employee", "employee_id"),
        {"comment": "校准调档对比留痕"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    session_id = Column(
        Integer,
        ForeignKey("calibration_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    employee_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="员工ID")
    result_id = Column(Integer, comment="关联 PerformanceResult.id（可选）")

    from_level = Column(String(10), comment="调前等级 S/A/B/C/D")
    to_level = Column(String(10), nullable=False, comment="调后等级")
    from_score = Column(Numeric(8, 2), comment="调前分数")
    to_score = Column(Numeric(8, 2), comment="调后分数")
    reason = Column(Text, comment="调档原因")
    adjusted_by = Column(Integer, ForeignKey("users.id"), comment="调整人")

    session = relationship("CalibrationSession", back_populates="adjustments")
