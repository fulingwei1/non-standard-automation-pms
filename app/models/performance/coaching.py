# -*- coding: utf-8 -*-
"""过程管理：周期 Check-in 与主管 1对1 辅导记录。"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class PerformanceCoachingSession(Base, TimestampMixin):
    """1对1 辅导 / 周期 Check-in 记录。"""

    __tablename__ = "performance_coaching_sessions"
    __table_args__ = (
        Index("idx_coach_employee", "employee_id"),
        Index("idx_coach_manager", "manager_id"),
        Index("idx_coach_period", "period"),
        Index("idx_coach_tenant", "tenant_id"),
        {"comment": "绩效过程辅导与 Check-in"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    employee_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="员工ID")
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="主管ID")

    # CHECKIN / ONE_ON_ONE
    session_type = Column(String(20), nullable=False, default="ONE_ON_ONE", comment="会话类型")
    period = Column(String(20), comment="考核周期 YYYY-MM 或 YYYY-Qn")
    session_date = Column(Date, nullable=False, comment="辅导/Check-in 日期")

    # 关联目标（可选）
    goal_type = Column(String(30), comment="关联目标类型")
    goal_id = Column(Integer, comment="关联目标ID")

    progress_summary = Column(Text, comment="进展摘要")
    confidence_score = Column(Numeric(4, 1), comment="当时信心指数 0-10")
    confidence_status = Column(String(10), comment="信心状态")
    risks_blockers = Column(Text, comment="风险与阻塞")
    coaching_feedback = Column(Text, comment="辅导反馈")
    next_actions = Column(Text, comment="下一步行动项（JSON 或文本）")

    # DRAFT / COMPLETED / CANCELLED
    status = Column(String(20), nullable=False, default="DRAFT", comment="状态")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    action_items = relationship(
        "CoachingActionItem",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class CoachingActionItem(Base, TimestampMixin):
    """辅导行动项及完成状态。"""

    __tablename__ = "coaching_action_items"
    __table_args__ = (
        Index("idx_coach_action_session", "session_id"),
        {"comment": "辅导行动项"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    session_id = Column(
        Integer,
        ForeignKey("performance_coaching_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = Column(String(200), nullable=False, comment="行动项标题")
    description = Column(Text, comment="描述")
    owner_id = Column(Integer, ForeignKey("users.id"), comment="责任人")
    due_date = Column(Date, comment="截止日期")
    # OPEN / DONE / CANCELLED
    status = Column(String(20), nullable=False, default="OPEN", comment="完成状态")
    completed_at = Column(DateTime, comment="完成时间")

    session = relationship("PerformanceCoachingSession", back_populates="action_items")
