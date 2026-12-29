# -*- coding: utf-8 -*-
"""目标对齐关联与信心指数记录。"""

from sqlalchemy import (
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
from app.models.base import Base, TimestampMixin


class GoalAlignmentLink(Base, TimestampMixin):
    """目标对齐关联：支持父子对齐与横向协同对齐。"""

    __tablename__ = "goal_alignment_links"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "source_type",
            "source_id",
            "target_type",
            "target_id",
            "alignment_type",
            name="uq_goal_alignment_link",
        ),
        Index("idx_goal_align_source", "source_type", "source_id"),
        Index("idx_goal_align_target", "target_type", "target_id"),
        Index("idx_goal_align_tenant", "tenant_id"),
        {"comment": "目标跨部门/横向对齐关联"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    # 来源目标：PERSONAL_KPI / DEPT_OBJECTIVE / CSF_KPI / ANNUAL_WORK
    source_type = Column(String(30), nullable=False, comment="来源目标类型")
    source_id = Column(Integer, nullable=False, comment="来源目标ID")

    # 目标目标
    target_type = Column(String(30), nullable=False, comment="对齐目标类型")
    target_id = Column(Integer, nullable=False, comment="对齐目标ID")

    # PARENT=父子承接, LATERAL=横向协同
    alignment_type = Column(String(20), nullable=False, default="LATERAL", comment="对齐类型")
    note = Column(Text, comment="对齐说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    is_active = Column(Integer, nullable=False, default=1, comment="是否有效 1/0")


class GoalConfidenceRecord(Base, TimestampMixin):
    """目标信心指数更新记录（0–10 分，绿黄红状态）。"""

    __tablename__ = "goal_confidence_records"
    __table_args__ = (
        Index("idx_goal_conf_target", "goal_type", "goal_id"),
        Index("idx_goal_conf_tenant", "tenant_id"),
        {"comment": "目标信心指数更新记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    goal_type = Column(String(30), nullable=False, comment="目标类型")
    goal_id = Column(Integer, nullable=False, comment="目标ID")

    confidence_score = Column(Numeric(4, 1), nullable=False, comment="信心指数 0-10")
    # GREEN / YELLOW / RED — 可由分数派生，也允许人工覆盖
    confidence_status = Column(String(10), nullable=False, comment="信心状态绿黄红")
    comment = Column(Text, comment="更新说明")
    recorded_by = Column(Integer, ForeignKey("users.id"), comment="记录人")
    recorded_at = Column(DateTime, comment="记录时间")

    # 当前有效快照标记：同一 goal 仅一条 is_current=1
    is_current = Column(Integer, nullable=False, default=1, comment="是否当前有效")
