# -*- coding: utf-8 -*-
"""绩效面谈与 C/D 级 PIP 改进计划。"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class PerformanceInterview(Base, TimestampMixin):
    """绩效面谈记录（含 C 级沟通提纲与双方签字确认）。"""

    __tablename__ = "performance_interviews"
    __table_args__ = (
        Index("idx_perf_interview_employee", "employee_id"),
        Index("idx_perf_interview_period", "period"),
        Index("idx_perf_interview_tenant", "tenant_id"),
        {"comment": "绩效面谈记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    employee_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="员工ID")
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="主管ID")
    period = Column(String(20), nullable=False, comment="考核周期")
    performance_level = Column(String(10), comment="绩效等级 S/A/B/C/D")
    result_id = Column(Integer, comment="关联 PerformanceResult.id")

    interview_at = Column(DateTime, comment="面谈时间")
    strengths = Column(Text, comment="优势")
    weaknesses = Column(Text, comment="不足")
    development_suggestions = Column(Text, comment="发展建议")
    # C 级面谈沟通提纲（模板填充后的内容）
    c_level_outline = Column(Text, comment="C级沟通提纲")
    manager_notes = Column(Text, comment="主管备注")

    # DRAFT / SUBMITTED / EMPLOYEE_CONFIRMED / APPEALED / CLOSED
    status = Column(String(30), nullable=False, default="DRAFT", comment="状态")

    manager_submitted_at = Column(DateTime, comment="主管提交时间")
    employee_confirmed_at = Column(DateTime, comment="员工签字确认时间")
    employee_signature = Column(String(100), comment="员工签字标识")
    appeal_at = Column(DateTime, comment="申诉时间")
    appeal_reason = Column(Text, comment="申诉原因")

    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    pips = relationship(
        "PerformancePIP",
        back_populates="interview",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PerformancePIP(Base, TimestampMixin):
    """绩效改进计划（针对 C/D 级，支持 30/60/90 天）。"""

    __tablename__ = "performance_pips"
    __table_args__ = (
        Index("idx_perf_pip_employee", "employee_id"),
        Index("idx_perf_pip_status", "status"),
        Index("idx_perf_pip_tenant", "tenant_id"),
        {"comment": "绩效改进计划 PIP"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    interview_id = Column(
        Integer, ForeignKey("performance_interviews.id", ondelete="SET NULL"), comment="关联面谈"
    )
    employee_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="员工ID")
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="主管ID")
    period = Column(String(20), comment="考核周期")
    performance_level = Column(String(10), nullable=False, comment="触发等级 C/D")

    # 30 / 60 / 90
    duration_days = Column(Integer, nullable=False, default=30, comment="PIP 天数")
    start_date = Column(Date, nullable=False, comment="开始日期")
    end_date = Column(Date, nullable=False, comment="结束日期")

    improvement_goals = Column(Text, nullable=False, comment="改进目标")
    success_criteria = Column(Text, nullable=False, comment="衡量标准")
    review_notes = Column(Text, comment="过程复盘")

    # ACTIVE / PASSED / EXTENDED / TRANSFERRED / TERMINATED / CANCELLED
    status = Column(String(30), nullable=False, default="ACTIVE", comment="状态")
    # PASSED / EXTENDED / TRANSFERRED / TERMINATED
    outcome = Column(String(30), comment="结案结论")
    outcome_notes = Column(Text, comment="结案说明")
    closed_at = Column(DateTime, comment="结案时间")
    closed_by = Column(Integer, ForeignKey("users.id"), comment="结案人")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    interview = relationship("PerformanceInterview", back_populates="pips")
    milestones = relationship(
        "PIPMilestone",
        back_populates="pip",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PIPMilestone.checkpoint_day",
    )


class PIPMilestone(Base, TimestampMixin):
    """PIP 里程碑检查点。"""

    __tablename__ = "pip_milestones"
    __table_args__ = (
        Index("idx_pip_milestone_pip", "pip_id"),
        {"comment": "PIP 里程碑检查点"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    pip_id = Column(
        Integer, ForeignKey("performance_pips.id", ondelete="CASCADE"), nullable=False
    )
    checkpoint_day = Column(Integer, nullable=False, comment="第 N 天检查点（如 15/30/60）")
    due_date = Column(Date, comment="计划检查日期")
    title = Column(String(200), nullable=False, comment="检查点标题")
    criteria = Column(Text, comment="检查标准")
    review_result = Column(Text, comment="复盘结果")
    # PENDING / PASSED / FAILED / SKIPPED
    status = Column(String(20), nullable=False, default="PENDING", comment="状态")
    reviewed_at = Column(DateTime, comment="复盘时间")
    reviewed_by = Column(Integer, ForeignKey("users.id"), comment="复盘人")

    pip = relationship("PerformancePIP", back_populates="milestones")
