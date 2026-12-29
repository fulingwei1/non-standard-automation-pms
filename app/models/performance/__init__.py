# -*- coding: utf-8 -*-
"""
绩效模型模块

聚合所有绩效管理相关的模型，保持向后兼容
"""
from .appeal_adjustment import PerformanceAdjustmentHistory, PerformanceAppeal
from .coaching import CoachingActionItem, PerformanceCoachingSession
from .contribution_ranking import PerformanceRankingSnapshot, ProjectContribution
from .contract import PerformanceContract, PerformanceContractItem
from .enums import (
    CalibrationSessionStatusEnum,
    CoachingSessionTypeEnum,
    EvaluationStatusEnum,
    EvaluatorTypeEnum,
    ForcedDistributionLevelEnum,
    GoalAlignmentTypeEnum,
    GoalConfidenceStatusEnum,
    IndicatorTypeEnum,
    InterviewStatusEnum,
    MonthlySummaryStatusEnum,
    PerformanceLevelEnum,
    PerformancePeriodTypeEnum,
    PerformanceStatusEnum,
    PIPOutcomeEnum,
    PIPStatusEnum,
)
from .forced_distribution import (
    CalibrationAdjustment,
    CalibrationSession,
    ForcedDistributionRule,
)
from .goal_alignment import GoalAlignmentLink, GoalConfidenceRecord
from .interview_pip import PerformanceInterview, PerformancePIP, PIPMilestone
from .loop_settings import PerformanceLoopSettings
from .monthly_system import (
    EvaluationWeightConfig,
    MonthlyWorkSummary,
    PerformanceEvaluationRecord,
)
from .period_indicator import PerformanceIndicator, PerformancePeriod
from .result_evaluation import PerformanceEvaluation, PerformanceResult

__all__ = [
    # Enums
    "PerformancePeriodTypeEnum",
    "PerformanceLevelEnum",
    "IndicatorTypeEnum",
    "PerformanceStatusEnum",
    "MonthlySummaryStatusEnum",
    "EvaluatorTypeEnum",
    "EvaluationStatusEnum",
    "ForcedDistributionLevelEnum",
    "GoalAlignmentTypeEnum",
    "GoalConfidenceStatusEnum",
    "CoachingSessionTypeEnum",
    "CalibrationSessionStatusEnum",
    "InterviewStatusEnum",
    "PIPStatusEnum",
    "PIPOutcomeEnum",
    # Period and Indicator
    "PerformanceContract",
    "PerformanceContractItem",
    "PerformancePeriod",
    "PerformanceIndicator",
    # Result and Evaluation
    "PerformanceResult",
    "PerformanceEvaluation",
    # Appeal and Adjustment
    "PerformanceAppeal",
    "PerformanceAdjustmentHistory",
    # Contribution and Ranking
    "ProjectContribution",
    "PerformanceRankingSnapshot",
    # Monthly System
    "MonthlyWorkSummary",
    "PerformanceEvaluationRecord",
    "EvaluationWeightConfig",
    # Performance Loop Enhancement
    "PerformanceLoopSettings",
    "GoalAlignmentLink",
    "GoalConfidenceRecord",
    "PerformanceCoachingSession",
    "CoachingActionItem",
    "ForcedDistributionRule",
    "CalibrationSession",
    "CalibrationAdjustment",
    "PerformanceInterview",
    "PerformancePIP",
    "PIPMilestone",
]
