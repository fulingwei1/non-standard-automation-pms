# -*- coding: utf-8 -*-
"""绩效闭环增强模块 - 租户级启停配置。"""

from sqlalchemy import Boolean, Column, ForeignKey, Integer, UniqueConstraint

from app.models.base import Base, TimestampMixin


class PerformanceLoopSettings(Base, TimestampMixin):
    """绩效闭环增强模块开关（按 tenant_id 隔离）。

    enabled=False 时整模块停用；各子开关控制对应能力是否开放写操作。
    默认全关，避免存量租户被动启用新流程。
    """

    __tablename__ = "performance_loop_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_perf_loop_settings_tenant"),
        {"comment": "绩效闭环增强模块启停配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )

    # 总开关
    enabled = Column(Boolean, nullable=False, default=False, comment="总开关：绩效闭环增强模块")

    # 分项开关
    goal_alignment_enabled = Column(
        Boolean, nullable=False, default=False, comment="目标跨部门对齐与信心指数"
    )
    coaching_enabled = Column(
        Boolean, nullable=False, default=False, comment="1对1 辅导与过程 Check-in"
    )
    forced_distribution_enabled = Column(
        Boolean, nullable=False, default=False, comment="强制分布规则与校准看板"
    )
    interview_pip_enabled = Column(
        Boolean, nullable=False, default=False, comment="绩效面谈签字与 C 级 PIP"
    )

    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")
