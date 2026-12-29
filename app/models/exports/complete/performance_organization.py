# -*- coding: utf-8 -*-
"""
完整模型导出 - 绩效和人员相关
"""

# API Key认证
from ...api_key import APIKey

# 时薪配置
from ...hourly_rate import HourlyRateConfig

# 组织架构V2
# 组织架构
from ...organization import (
    AssignmentType,
    ContractReminder,
    Department,
    Employee,
    EmployeeContract,
    EmployeeHrProfile,
    EmployeeOrgAssignment,
    HrTransaction,
    JobLevel,
    JobLevelCategory,
    OrganizationUnit,
    OrganizationUnitType,
    Position,
    PositionCategory,
    PositionRole,
    SalaryRecord,
)

# 绩效管理
from ...performance import (
    CalibrationAdjustment,
    CalibrationSession,
    CoachingActionItem,
    EvaluationWeightConfig,
    ForcedDistributionRule,
    GoalAlignmentLink,
    GoalConfidenceRecord,
    MonthlyWorkSummary,
    PerformanceAdjustmentHistory,
    PerformanceAppeal,
    PerformanceCoachingSession,
    PerformanceEvaluation,
    PerformanceEvaluationRecord,
    PerformanceIndicator,
    PerformanceInterview,
    PerformanceLoopSettings,
    PerformancePeriod,
    PerformancePIP,
    PerformanceRankingSnapshot,
    PerformanceResult,
    PIPMilestone,
    ProjectContribution,
)

# 资格认证
from ...qualification import (
    EmployeeQualification,
    PositionCompetencyModel,
    QualificationAssessment,
    QualificationLevel,
)

# 用户会话
from ...session import UserSession

# 人员匹配
from ...staff_matching import (
    HrAIMatchingLog,
    HrEmployeeProfile,
    HrEmployeeTagEvaluation,
    HrProjectPerformance,
    HrTagDict,
    MesProjectStaffingNeed,
)

# 租户
from ...tenant import Tenant, TenantPlan, TenantStatus

# 用户权限
from ...user import (
    ApiPermission,
    PermissionAudit,
    Role,
    RoleApiPermission,
    User,
    UserRole,
)

__all__ = [
    # User - 新模型
    "User",
    "Role",
    "ApiPermission",
    "RoleApiPermission",
    "UserRole",
    "PermissionAudit",
    "UserSession",
    "APIKey",  # API Key认证
    # Tenant
    "Tenant",
    "TenantPlan",
    "TenantStatus",
    # Organization
    "Department",
    "Employee",
    "EmployeeHrProfile",
    "HrTransaction",
    "EmployeeContract",
    "ContractReminder",
    "SalaryRecord",
    # Organization V2
    "OrganizationUnit",
    "Position",
    "JobLevel",
    "EmployeeOrgAssignment",
    "PositionRole",
    "OrganizationUnitType",
    "PositionCategory",
    "JobLevelCategory",
    "AssignmentType",
    # Performance
    "PerformancePeriod",
    "PerformanceIndicator",
    "PerformanceResult",
    "PerformanceEvaluation",
    "PerformanceAppeal",
    "ProjectContribution",
    "PerformanceRankingSnapshot",
    "PerformanceAdjustmentHistory",
    "MonthlyWorkSummary",
    "PerformanceEvaluationRecord",
    "EvaluationWeightConfig",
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
    # Staff Matching
    "HrTagDict",
    "HrEmployeeTagEvaluation",
    "HrEmployeeProfile",
    "HrProjectPerformance",
    "MesProjectStaffingNeed",
    "HrAIMatchingLog",
    # Qualification
    "QualificationLevel",
    "PositionCompetencyModel",
    "EmployeeQualification",
    "QualificationAssessment",
    # Hourly Rate
    "HourlyRateConfig",
]
