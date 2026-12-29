# -*- coding: utf-8 -*-
"""绩效闭环增强模块 - Pydantic schemas。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- 模块开关 ----------


class PerformanceLoopSettingsBase(BaseModel):
    enabled: bool = False
    goal_alignment_enabled: bool = False
    coaching_enabled: bool = False
    forced_distribution_enabled: bool = False
    interview_pip_enabled: bool = False


class PerformanceLoopSettingsUpdate(PerformanceLoopSettingsBase):
    """更新开关；字段均可选，仅提交的字段会被更新。"""

    enabled: Optional[bool] = None
    goal_alignment_enabled: Optional[bool] = None
    coaching_enabled: Optional[bool] = None
    forced_distribution_enabled: Optional[bool] = None
    interview_pip_enabled: Optional[bool] = None


class PerformanceLoopSettingsResponse(PerformanceLoopSettingsBase):
    id: Optional[int] = None
    tenant_id: Optional[int] = None
    updated_by: Optional[int] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class FeatureDisabledResponse(BaseModel):
    """功能未启用时的可控状态提示。"""

    code: str = "FEATURE_DISABLED"
    feature: str
    detail: str
    settings: PerformanceLoopSettingsResponse


# ---------- 目标对齐 ----------


class GoalAlignmentCreate(BaseModel):
    source_type: str
    source_id: int
    target_type: str
    target_id: int
    alignment_type: str = "LATERAL"
    note: Optional[str] = None


class GoalAlignmentResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    source_type: str
    source_id: int
    target_type: str
    target_id: int
    alignment_type: str
    note: Optional[str] = None
    created_by: Optional[int] = None
    is_active: int = 1
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class GoalConfidenceCreate(BaseModel):
    goal_type: str
    goal_id: int
    confidence_score: Decimal = Field(..., ge=0, le=10)
    confidence_status: Optional[str] = None
    comment: Optional[str] = None


class GoalConfidenceResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    goal_type: str
    goal_id: int
    confidence_score: Decimal
    confidence_status: str
    comment: Optional[str] = None
    recorded_by: Optional[int] = None
    recorded_at: Optional[datetime] = None
    is_current: int = 1

    model_config = ConfigDict(from_attributes=True)


# ---------- 辅导 / Check-in ----------


class CoachingActionItemCreate(BaseModel):
    title: str
    description: Optional[str] = None
    owner_id: Optional[int] = None
    due_date: Optional[date] = None


class CoachingActionItemResponse(BaseModel):
    id: int
    session_id: int
    title: str
    description: Optional[str] = None
    owner_id: Optional[int] = None
    due_date: Optional[date] = None
    status: str
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class CoachingSessionCreate(BaseModel):
    employee_id: int
    manager_id: Optional[int] = None
    session_type: str = "ONE_ON_ONE"
    period: Optional[str] = None
    session_date: date
    goal_type: Optional[str] = None
    goal_id: Optional[int] = None
    progress_summary: Optional[str] = None
    confidence_score: Optional[Decimal] = Field(None, ge=0, le=10)
    confidence_status: Optional[str] = None
    risks_blockers: Optional[str] = None
    coaching_feedback: Optional[str] = None
    next_actions: Optional[str] = None
    action_items: Optional[List[CoachingActionItemCreate]] = None


class CoachingSessionUpdate(BaseModel):
    progress_summary: Optional[str] = None
    confidence_score: Optional[Decimal] = Field(None, ge=0, le=10)
    confidence_status: Optional[str] = None
    risks_blockers: Optional[str] = None
    coaching_feedback: Optional[str] = None
    next_actions: Optional[str] = None
    status: Optional[str] = None


class CoachingSessionResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    employee_id: int
    manager_id: int
    session_type: str
    period: Optional[str] = None
    session_date: date
    goal_type: Optional[str] = None
    goal_id: Optional[int] = None
    progress_summary: Optional[str] = None
    confidence_score: Optional[Decimal] = None
    confidence_status: Optional[str] = None
    risks_blockers: Optional[str] = None
    coaching_feedback: Optional[str] = None
    next_actions: Optional[str] = None
    status: str
    action_items: List[CoachingActionItemResponse] = []
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------- 强制分布 ----------


class ForcedDistributionRuleCreate(BaseModel):
    scope_type: str = "COMPANY"
    scope_id: Optional[int] = None
    period: str
    period_type: str = "YEARLY"
    s_min: Decimal = Decimal("0")
    s_max: Decimal = Decimal("10")
    a_min: Decimal = Decimal("10")
    a_max: Decimal = Decimal("30")
    b_min: Decimal = Decimal("40")
    b_max: Decimal = Decimal("70")
    c_min: Decimal = Decimal("5")
    c_max: Decimal = Decimal("20")
    d_min: Decimal = Decimal("0")
    d_max: Decimal = Decimal("10")
    small_team_threshold: int = 5
    remark: Optional[str] = None


class ForcedDistributionRuleUpdate(BaseModel):
    s_min: Optional[Decimal] = None
    s_max: Optional[Decimal] = None
    a_min: Optional[Decimal] = None
    a_max: Optional[Decimal] = None
    b_min: Optional[Decimal] = None
    b_max: Optional[Decimal] = None
    c_min: Optional[Decimal] = None
    c_max: Optional[Decimal] = None
    d_min: Optional[Decimal] = None
    d_max: Optional[Decimal] = None
    small_team_threshold: Optional[int] = None
    is_active: Optional[bool] = None
    remark: Optional[str] = None


class ForcedDistributionRuleResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    scope_type: str
    scope_id: Optional[int] = None
    period: str
    period_type: str
    s_min: Optional[Decimal] = None
    s_max: Optional[Decimal] = None
    a_min: Optional[Decimal] = None
    a_max: Optional[Decimal] = None
    b_min: Optional[Decimal] = None
    b_max: Optional[Decimal] = None
    c_min: Optional[Decimal] = None
    c_max: Optional[Decimal] = None
    d_min: Optional[Decimal] = None
    d_max: Optional[Decimal] = None
    small_team_threshold: int
    is_active: bool
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CalibrationAdjustmentCreate(BaseModel):
    employee_id: int
    result_id: Optional[int] = None
    from_level: Optional[str] = None
    to_level: str
    from_score: Optional[Decimal] = None
    to_score: Optional[Decimal] = None
    reason: Optional[str] = None


class CalibrationAdjustmentResponse(BaseModel):
    id: int
    session_id: int
    employee_id: int
    result_id: Optional[int] = None
    from_level: Optional[str] = None
    to_level: str
    from_score: Optional[Decimal] = None
    to_score: Optional[Decimal] = None
    reason: Optional[str] = None
    adjusted_by: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class CalibrationSessionCreate(BaseModel):
    title: str
    period: str
    scope_type: str = "COMPANY"
    scope_id: Optional[int] = None
    rule_id: Optional[int] = None
    meeting_at: Optional[datetime] = None
    participants: Optional[str] = None
    notes: Optional[str] = None


class CalibrationSessionResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    title: str
    period: str
    scope_type: str
    scope_id: Optional[int] = None
    rule_id: Optional[int] = None
    status: str
    meeting_at: Optional[datetime] = None
    notes: Optional[str] = None
    distribution_snapshot: Optional[str] = None
    warning_snapshot: Optional[str] = None
    executive_override: bool = False
    override_reason: Optional[str] = None
    adjustments: List[CalibrationAdjustmentResponse] = []
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class DistributionBoardResponse(BaseModel):
    period: str
    scope_type: str
    scope_id: Optional[int] = None
    total_count: int
    small_team_exempt: bool
    distribution: Dict[str, int]
    percentages: Dict[str, float]
    targets: Dict[str, Dict[str, float]]
    warnings: List[Dict[str, Any]]
    rule_id: Optional[int] = None


class ConfirmCalibrationRequest(BaseModel):
    executive_override: bool = False
    override_reason: Optional[str] = None


# ---------- 面谈 / PIP ----------


class InterviewCreate(BaseModel):
    employee_id: int
    manager_id: Optional[int] = None
    period: str
    performance_level: Optional[str] = None
    result_id: Optional[int] = None
    interview_at: Optional[datetime] = None
    strengths: Optional[str] = None
    weaknesses: Optional[str] = None
    development_suggestions: Optional[str] = None
    c_level_outline: Optional[str] = None
    manager_notes: Optional[str] = None


class InterviewUpdate(BaseModel):
    interview_at: Optional[datetime] = None
    strengths: Optional[str] = None
    weaknesses: Optional[str] = None
    development_suggestions: Optional[str] = None
    c_level_outline: Optional[str] = None
    manager_notes: Optional[str] = None
    performance_level: Optional[str] = None


class InterviewResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    employee_id: int
    manager_id: int
    period: str
    performance_level: Optional[str] = None
    result_id: Optional[int] = None
    interview_at: Optional[datetime] = None
    strengths: Optional[str] = None
    weaknesses: Optional[str] = None
    development_suggestions: Optional[str] = None
    c_level_outline: Optional[str] = None
    manager_notes: Optional[str] = None
    status: str
    manager_submitted_at: Optional[datetime] = None
    employee_confirmed_at: Optional[datetime] = None
    employee_signature: Optional[str] = None
    appeal_at: Optional[datetime] = None
    appeal_reason: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InterviewConfirmRequest(BaseModel):
    signature: Optional[str] = None


class InterviewAppealRequest(BaseModel):
    reason: str


class PIPCreate(BaseModel):
    interview_id: Optional[int] = None
    employee_id: int
    manager_id: Optional[int] = None
    period: Optional[str] = None
    performance_level: str = "C"
    duration_days: int = Field(30, description="30/60/90")
    start_date: Optional[date] = None
    improvement_goals: str
    success_criteria: str


class PIPMilestoneResponse(BaseModel):
    id: int
    pip_id: int
    checkpoint_day: int
    due_date: Optional[date] = None
    title: str
    criteria: Optional[str] = None
    review_result: Optional[str] = None
    status: str
    reviewed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PIPCloseRequest(BaseModel):
    outcome: str  # PASSED / EXTENDED / TRANSFERRED / TERMINATED
    outcome_notes: Optional[str] = None


class PIPMilestoneReviewRequest(BaseModel):
    review_result: str
    status: str = "PASSED"  # PASSED / FAILED / SKIPPED


class PIPResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    interview_id: Optional[int] = None
    employee_id: int
    manager_id: int
    period: Optional[str] = None
    performance_level: str
    duration_days: int
    start_date: date
    end_date: date
    improvement_goals: str
    success_criteria: str
    review_notes: Optional[str] = None
    status: str
    outcome: Optional[str] = None
    outcome_notes: Optional[str] = None
    closed_at: Optional[datetime] = None
    milestones: List[PIPMilestoneResponse] = []
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# C 级面谈提纲模板
C_LEVEL_OUTLINE_TEMPLATE = """【C 级绩效面谈沟通提纲】
1. 开场：说明面谈目的，确认绩效等级与考核周期。
2. 回顾：对照目标与关键成果，说明评分依据与事实证据。
3. 优势：肯定可延续的工作表现。
4. 不足：明确待改进领域与影响。
5. 改进期望：约定改进目标、衡量标准与时间节点。
6. PIP 说明：如需启动 30/60/90 天改进计划，说明流程与支持资源。
7. 员工意见：倾听反馈，记录申诉意向（如有）。
8. 确认：双方确认面谈记录并签字。
"""
