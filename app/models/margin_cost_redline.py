# -*- coding: utf-8 -*-
"""项目毛利动态预警与成本红线：阈值配置与处置记录（只读看板配套）。"""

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


class MarginCostRedlineThreshold(Base, TimestampMixin):
    """租户级 / 项目级成本红线阈值。

    project_id 为空表示租户默认；非空表示覆盖该项目。
    """

    __tablename__ = "margin_cost_redline_thresholds"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, comment="项目ID（空=租户默认）"
    )

    # 预算消耗率黄灯（%）
    budget_burn_yellow_pct = Column(
        Numeric(5, 2), default=85, nullable=False, comment="预算消耗率黄灯阈值(%)"
    )
    # 进度落后判定：消耗率 - 进度 超过该百分点则视为落后
    progress_lag_pct = Column(
        Numeric(5, 2), default=10, nullable=False, comment="进度落后判定百分点"
    )
    # 预计毛利率黄灯 / 红灯 / 亏本红线
    forecast_margin_yellow_pct = Column(
        Numeric(5, 2), default=20, nullable=False, comment="预计毛利率黄灯(%)"
    )
    forecast_margin_red_pct = Column(
        Numeric(5, 2), default=10, nullable=False, comment="预计毛利率红灯(%)"
    )
    loss_margin_red_pct = Column(
        Numeric(5, 2), default=0, nullable=False, comment="亏本红灯毛利率(%)"
    )

    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    remark = Column(Text, comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="更新人")

    project = relationship("Project", foreign_keys=[project_id])
    updater = relationship("User", foreign_keys=[updated_by])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_id", name="uq_margin_redline_threshold_tenant_project"
        ),
        Index("idx_margin_redline_threshold_tenant", "tenant_id"),
        {"comment": "毛利成本红线阈值配置"},
    )


class MarginCostRedlineDisposition(Base, TimestampMixin):
    """管理层对红线预警的批示与处置状态。"""

    __tablename__ = "margin_cost_redline_dispositions"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )

    risk_level = Column(String(20), nullable=False, comment="风险等级：GREEN/YELLOW/RED")
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="处置状态：OPEN/ACKNOWLEDGED/MITIGATING/CLOSED",
    )
    root_causes = Column(Text, comment="风险原因说明（JSON 数组文本）")
    suggested_actions = Column(Text, comment="建议止损动作（JSON 数组文本）")
    management_note = Column(Text, comment="管理层批示")
    handled_by = Column(Integer, ForeignKey("users.id"), comment="处置人")
    handled_at = Column(DateTime, comment="处置时间")

    project = relationship("Project", foreign_keys=[project_id])
    handler = relationship("User", foreign_keys=[handled_by])

    __table_args__ = (
        Index("idx_margin_redline_disp_tenant", "tenant_id"),
        Index("idx_margin_redline_disp_project", "project_id"),
        Index("idx_margin_redline_disp_status", "status"),
        {"comment": "毛利成本红线处置记录"},
    )
