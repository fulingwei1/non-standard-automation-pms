# -*- coding: utf-8 -*-
"""
数据模型包

导出所有ORM模型供外部使用

注意：此文件包含所有模型的导出。
如需按业务域分组导入，可以使用可选的分组导出模块（app/models/exports/complete/）：
    from app.models.exports.complete.project_related import Project, Task
    from app.models.exports.complete.material_purchase import Material, BomHeader
    # 等等...

但原有的导入方式仍然有效（推荐）：
    from app.models import Project, Material, User
"""

# Change Impact Analysis System
from .change_impact import (  # noqa: F401
    ChangeImpactAnalysis,
    ChangeResponseSuggestion,
)

# Project-Change (ECN) Integration
from .project.change_impact import ProjectChangeImpact  # noqa: F401

# Change Request System
from .change_request import (  # noqa: F401
    ChangeApprovalRecord,
    ChangeNotification,
    ChangeRequest,
)
from .dashboard_chart_config import DashboardChartConfig  # noqa: F401

# 枚举补充导出（向后兼容）
from .enums import ApprovalRecordStatusEnum, DataScopeEnum  # noqa: F401
from .engineer_performance import (  # noqa: F401
    CodeModule,
    CodeReviewRecord,
    CollaborationRating,
    ComponentSelection,
    DesignReuseRecord,
    DesignReview,
    ElectricalDrawingVersion,
    ElectricalFaultRecord,
    EngineerDimensionConfig,
    EngineerProfile,
    KnowledgeContribution,
    KnowledgeReuseLog,
    MechanicalDebugIssue,
    PlcModuleLibrary,
    PlcProgramVersion,
    TestBugRecord,
)
from .after_sales import (  # noqa: F401
    AfterSalesCostEntry,
    AfterSalesFeedback,
    AfterSalesFieldService,
    AfterSalesKnowledge,
    AfterSalesMaintenance,
    AfterSalesSLA,
    AfterSalesSatisfaction,
    AfterSalesSpareIssue,
    AfterSalesSparePart,
    AfterSalesWarranty,
)

# Import models from complete directory instead of deprecated main
from .exports.complete import *

# Inventory Tracking System
from .inventory_tracking import (  # noqa: F401
    MaterialReservation,
    MaterialStock,
    MaterialTransaction,
    StockAdjustment,
    StockCountDetail,
    StockCountTask,
)

# Security & Authentication
from .login_attempt import LoginAttempt  # noqa: F401

# Kitting Optimization (expedite, alternatives)
from .kitting_optimization import ExpediteRecord, MaterialAlternative  # noqa: F401

# Mobile workshop (scan / expedite / exception photos)
from .mobile_workshop import (  # noqa: F401
    MobileExceptionPhoto,
    MobileWorkshopExpediteRequest,
)

# Material Shortage (from material.py)
from .material import MaterialShortage  # noqa: F401
from .material_progress_subscription import MaterialProgressSubscription  # noqa: F401
from .performance import (  # noqa: F401
    CalibrationAdjustment,
    CalibrationSession,
    CoachingActionItem,
    ForcedDistributionRule,
    GoalAlignmentLink,
    GoalConfidenceRecord,
    PerformanceContract,
    PerformanceContractItem,
    PerformanceCoachingSession,
    PerformanceInterview,
    PerformanceLoopSettings,
    PerformancePIP,
    PIPMilestone,
)
from .presale_ai import (  # noqa: F401
    PresaleAIAuditLog,
    PresaleAIConfig,
    PresaleAIFeedback,
    PresaleAIUsageStats,
    PresaleAIWorkflowLog,
)
from .presale_ai_emotion_analysis import PresaleAIEmotionAnalysis  # noqa: F401
from .presale_ai_qa import PresaleAIQA  # noqa: F401
from .presale_ai_quotation import (  # noqa: F401
    PresaleAIQuotation,
    QuotationVersion,
)
from .presale_ai_requirement_analysis import PresaleAIRequirementAnalysis  # noqa: F401
from .presale_ai_solution import (  # noqa: F401
    PresaleAIGenerationLog,
    PresaleAISolution,
)
from .presale_emotion_trend import PresaleEmotionTrend  # noqa: F401
from .presale_expense import PresaleExpense  # noqa: F401
from .presale_follow_up_reminder import PresaleFollowUpReminder  # noqa: F401

# AI Knowledge Base & Presale AI System
from .presale_knowledge_case import PresaleKnowledgeCase  # noqa: F401
from .presale_mobile import (  # noqa: F401
    PresaleMobileAssistantChat,
    PresaleMobileOfflineData,
    PresaleMobileQuickEstimate,
    PresaleVisitRecord,
)

# Project Schedule Prediction System
from .project.schedule_prediction import (  # noqa: F401
    CatchUpSolution,
    ProjectSchedulePrediction,
    ScheduleAlert,
)

# Purchase Intelligence System
from .purchase_intelligence import (  # noqa: F401
    PurchaseOrderTracking,
    PurchaseSuggestion,
    SupplierPerformance,
    SupplierQuotation,
)

# Quality Risk Detection System
from .quality_risk_detection import (  # noqa: F401
    QualityRiskDetection,
    QualityTestRecommendation,
    RiskCategoryEnum,
    RiskLevelEnum,
    RiskSourceEnum,
    RiskStatusEnum,
    TestPriorityEnum,
    TestRecommendationStatusEnum,
)

# Report System
from .report import (  # noqa: F401
    ArchiveStatusEnum,
    DeliveryMethodEnum,
    FrequencyEnum,
    GeneratedByEnum,
    OutputFormatEnum,
    RecipientTypeEnum,
    ReportArchive,
    ReportRecipient,
    ReportTypeEnum,
    TimesheetReportTemplate,
)
from .sales.presale_ai_cost import (  # noqa: F401
    PresaleAICostEstimation,
    PresaleCostHistory,
    PresaleCostOptimizationRecord,
)
from .sales.presale_ai_win_rate import (  # noqa: F401
    PresaleAIWinRate,
    PresaleWinRateHistory,
)

# Smart Shortage Alert System
from .shortage.smart_alert import (
    MaterialDemandForecast,
)
from .shortage.smart_alert import (  # noqa: F401  # Alias for consistency
    ShortageAlert as ShortageAlertEnhanced,
)
from .shortage.smart_alert import (
    ShortageHandlingPlan,
)
from .two_factor import User2FABackupCode, User2FASecret  # noqa: F401

__all__ = [
    # Base
    "Base",
    "TimestampMixin",
    "get_engine",
    "get_session",
    "init_db",
    # Tenant
    "Tenant",
    "TenantStatus",
    "TenantPlan",
    # User
    "User",
    "Role",
    "ApiPermission",
    "RoleApiPermission",
    "UserRole",
    "PermissionAudit",
    "UserSession",
    "LoginAttempt",
    "User2FASecret",
    "User2FABackupCode",
    "DashboardChartConfig",
    # Project
    "Project",
    "Machine",
    "ProjectStage",
    "ProjectStatus",
    "ProjectMember",
    "ProjectMilestone",
    "ProjectPaymentPlan",
    "ProjectCost",
    "FinancialProjectCost",
    "ProjectDocument",
    "Customer",
    "ProjectStatusLog",
    "ProjectTemplate",
    "ProjectMemberContribution",
    # Earned Value Management (EVM)
    "EarnedValueData",
    "EarnedValueSnapshot",
    # Cost Prediction & Optimization
    "CostPrediction",
    "CostOptimizationSuggestion",
    # Budget
    "ProjectBudget",
    "ProjectBudgetItem",
    "ProjectCostAllocationRule",
    # Material
    "Material",
    "MaterialCategory",
    "Vendor",
    "MaterialSupplier",
    "BomHeader",
    "BomItem",
    "MaterialShortage",
    "MaterialProgressSubscription",
    # Shortage
    "ShortageReport",
    "MaterialArrival",
    "ArrivalFollowUp",
    "MaterialSubstitution",
    "MaterialTransfer",
    "WorkOrderBom",
    "MaterialRequirement",
    "KitCheck",
    "AlertHandleLog",
    "ShortageDailyReport",
    # ShortageAlert 已废弃 - 使用 AlertRecord.target_type='SHORTAGE'
    # Purchase
    "PurchaseOrder",
    "PurchaseOrderItem",
    "GoodsReceipt",
    "GoodsReceiptItem",
    "PurchaseRequest",
    "PurchaseRequestItem",
    # ECN
    "Ecn",
    "EcnEvaluation",
    "EcnApproval",
    "EcnTask",
    "EcnAffectedMaterial",
    "EcnAffectedOrder",
    "EcnLog",
    "EcnType",
    "EcnApprovalMatrix",
    # Acceptance
    "AcceptanceTemplate",
    "TemplateCategory",
    "TemplateCheckItem",
    "AcceptanceOrder",
    "AcceptanceOrderItem",
    "AcceptanceIssue",
    "IssueFollowUp",
    "AcceptanceSignature",
    "AcceptanceReport",
    "AcceptanceEvidenceAuditLog",
    # Issue
    "Issue",
    "IssueFollowUpRecord",
    "IssueStatisticsSnapshot",
    "IssueTemplate",
    "SolutionTemplate",
    # Outsourcing
    "OutsourcingOrder",
    "OutsourcingOrderItem",
    "OutsourcingDelivery",
    "OutsourcingDeliveryItem",
    "OutsourcingInspection",
    "OutsourcingPayment",
    "OutsourcingEvaluation",
    "OutsourcingProgress",
    "OutsourcingMachiningTrack",
    "OutsourcingMachiningStageLog",
    "OutsourcingIqcInspection",
    "OutsourcingIqcDisposition",
    "OutsourcingVendorPerfScore",
    # Alert
    "AlertRule",
    "AlertRecord",
    "AlertNotification",
    "ExceptionEvent",
    "ExceptionAction",
    "ExceptionEscalation",
    "AlertStatistics",
    "ProjectHealthSnapshot",
    "AlertRuleTemplate",
    "AlertSubscription",
    # Scheduler Config
    "SchedulerTaskConfig",
    # Production
    "Workshop",
    "Workstation",
    "Worker",
    "WorkerSkill",
    "ProcessDict",
    "Equipment",
    "EquipmentMaintenance",
    "ProductionPlan",
    "WorkOrder",
    "WorkReport",
    "ProductionException",
    "MaterialRequisition",
    "MaterialRequisitionItem",
    "ProductionDailyReport",
    # PMO
    "PmoProjectInitiation",
    "PmoProjectPhase",
    "PmoChangeRequest",
    "PmoProjectRisk",
    "PmoProjectCost",
    "PmoMeeting",
    "PmoResourceAllocation",
    "PmoProjectClosure",
    # Task Center
    "TaskUnified",
    "JobDutyTemplate",
    "TaskOperationLog",
    "TaskComment",
    "TaskReminder",
    # Presale
    "PresaleSupportTicket",
    "PresaleTicketDeliverable",
    "PresaleTicketProgress",
    "PresaleSolution",
    "PresaleSolutionCost",
    "PresaleSolutionTemplate",
    "PresaleWorkload",
    "PresaleCustomerTechProfile",
    "PresaleTenderRecord",
    # Performance
    "PerformancePeriod",
    "PerformanceIndicator",
    "PerformanceResult",
    "PerformanceEvaluation",
    "PerformanceAppeal",
    "ProjectContribution",
    "PerformanceRankingSnapshot",
    "PerformanceAdjustmentHistory",
    "PerformanceContract",
    "PerformanceContractItem",
    # Engineer Performance
    "EngineerProfile",
    "EngineerDimensionConfig",
    "CollaborationRating",
    "KnowledgeContribution",
    "KnowledgeReuseLog",
    "DesignReview",
    "MechanicalDebugIssue",
    "DesignReuseRecord",
    "TestBugRecord",
    "CodeReviewRecord",
    "CodeModule",
    "ElectricalDrawingVersion",
    "PlcProgramVersion",
    "PlcModuleLibrary",
    "ComponentSelection",
    "ElectricalFaultRecord",
    # New Performance System
    "MonthlyWorkSummary",
    "PerformanceEvaluationRecord",
    "EvaluationWeightConfig",
    # Timesheet
    "Timesheet",
    "TimesheetBatch",
    "TimesheetSummary",
    "OvertimeApplication",
    "TimesheetApprovalLog",
    "TimesheetRule",
    # Report Center
    "ReportTemplate",
    "ReportDefinition",
    "ReportGeneration",
    "ReportSubscription",
    "DataImportTask",
    "DataExportTask",
    "ImportTemplate",
    # Stage Template
    "StageTemplate",
    "StageDefinition",
    "NodeDefinition",
    "ProjectStageInstance",
    "ProjectNodeInstance",
    "NodeTask",
    # Technical Spec
    "TechnicalSpecRequirement",
    "SpecMatchRecord",
    # Progress
    "WbsTemplate",
    "WbsTemplateTask",
    "Task",
    "TaskDependency",
    "ProgressLog",
    "ScheduleBaseline",
    "BaselineTask",
    "ProgressReport",
    # Notification
    "Notification",
    "NotificationSettings",
    # Sales
    "Lead",
    "LeadFollowUp",
    "Opportunity",
    "OpportunityRequirement",
    "Quote",
    "QuoteVersion",
    "QuoteItem",
    "QuoteCostTemplate",
    "PurchaseMaterialCost",
    "MaterialCostUpdateReminder",
    "CpqRuleSet",
    "QuoteTemplate",
    "QuoteTemplateVersion",
    "ContractTemplate",
    "ContractTemplateVersion",
    "Contract",
    "ContractDeliverable",
    "ContractAmendment",
    "Invoice",
    "ReceivableDispute",
    "SalesTarget",
    # Technical Assessment
    "TechnicalAssessment",
    "ScoringRule",
    "FailureCase",
    "LeadRequirementDetail",
    "RequirementFreeze",
    "OpenItem",
    "AIClarification",
    "ApprovalRecordStatusEnum",
    # Business Support
    "BiddingProject",
    "BiddingDocument",
    "ContractReview",
    "ContractSealRecord",
    "PaymentReminder",
    "DocumentArchive",
    "SalesOrder",
    "SalesOrderItem",
    "DeliveryOrder",
    "AcceptanceTracking",
    "AcceptanceTrackingRecord",
    "Reconciliation",
    "InvoiceRequest",
    "CustomerSupplierRegistration",
    # Service
    "AfterSalesFeedback",
    "AfterSalesMaintenance",
    "AfterSalesWarranty",
    "AfterSalesSparePart",
    "AfterSalesSpareIssue",
    "AfterSalesCostEntry",
    "AfterSalesFieldService",
    "AfterSalesSLA",
    "AfterSalesSatisfaction",
    "AfterSalesKnowledge",
    "ServiceTicket",
    "ServiceTicketProject",
    "ServiceTicketCcUser",
    "ServiceRecord",
    "CustomerCommunication",
    "CustomerSatisfaction",
    "KnowledgeBase",
    # Pitfall
    "Pitfall",
    "PitfallRecommendation",
    "PitfallLearningProgress",
    # SLA
    "SLAPolicy",
    "SLAMonitor",
    "SLAStatusEnum",
    # Installation Dispatch
    "InstallationDispatchOrder",
    "InstallationDispatchTaskTypeEnum",
    "InstallationDispatchStatusEnum",
    "InstallationDispatchPriorityEnum",
    # RD Project
    "RdProjectCategory",
    "RdProject",
    "RdCostType",
    "RdCost",
    "RdCostAllocationRule",
    "RdReportRecord",
    # RD Prototype Ledger
    "RdPrototype",
    "RdPrototypeStatusLog",
    "RdPrototypeMovement",
    "RdScrapDisposal",
    # Distributor / Trade IPO control (ZG-069/075/076/084)
    "Distributor",
    "DistributorSellthroughReport",
    "DistributorRebate",
    "SparePartSalesOrder",
    "TradeBusinessTransaction",
    # Project Review
    "ProjectReview",
    "ProjectLesson",
    "ProjectBestPractice",
    # Technical Review
    "TechnicalReview",
    "ReviewParticipant",
    "ReviewMaterial",
    "ReviewChecklistRecord",
    "ReviewIssue",
    # Bonus
    "BonusRule",
    "BonusCalculation",
    "BonusDistribution",
    "TeamBonusAllocation",
    "BonusAllocationSheet",
    # Project Evaluation
    "ProjectEvaluation",
    "ProjectEvaluationDimension",
    # Hourly Rate
    "HourlyRateConfig",
    # Qualification
    "QualificationLevel",
    "PositionCompetencyModel",
    "EmployeeQualification",
    "QualificationAssessment",
    # Assembly Kit Analysis
    "AssemblyStage",
    "AssemblyTemplate",
    "CategoryStageMapping",
    "BomItemAssemblyAttrs",
    "MaterialReadiness",
    "ShortageDetail",
    "ShortageAlertRule",
    "SchedulingSuggestion",
    # Staff Matching
    "HrTagDict",
    "HrEmployeeTagEvaluation",
    "HrEmployeeProfile",
    "HrProjectPerformance",
    "MesProjectStaffingNeed",
    "HrAIMatchingLog",
    # Project Role Config
    "ProjectRoleType",
    "ProjectRoleConfig",
    "RoleCategoryEnum",
    "ProjectRoleCodeEnum",
    # Management Rhythm
    "ManagementRhythmConfig",
    "StrategicMeeting",
    "MeetingActionItem",
    "RhythmDashboardSnapshot",
    "MeetingReport",
    "MeetingReportConfig",
    "ReportMetricDefinition",
    # Culture Wall
    "CultureWallContent",
    "PersonalGoal",
    "CultureWallReadRecord",
    "CultureWallConfig",
    # Work Log
    "WorkLog",
    "WorkLogConfig",
    "WorkLogMention",
    # Organization
    "Department",
    "Employee",
    "EmployeeHrProfile",
    "HrTransaction",
    "EmployeeContract",
    "ContractReminder",
    "SalaryRecord",
    # Finance - 融资模块已废弃删除
    # Standard Cost
    "StandardCost",
    "StandardCostHistory",
    # Presale Expense
    "PresaleExpense",
    # Pipeline Analysis
    "PipelineBreakRecord",
    "PipelineHealthSnapshot",
    "AccountabilityRecord",
    # Organization V2 - 灵活组织架构
    "OrganizationUnit",
    "Position",
    "JobLevel",
    "EmployeeOrgAssignment",
    "PositionRole",
    "OrganizationUnitType",
    "PositionCategory",
    "JobLevelCategory",
    "AssignmentType",
    # Permission V2 - 灵活权限系统
    "DataScopeRule",
    "RoleDataScope",
    "PermissionGroup",
    "MenuPermission",
    "RoleMenu",
    "ScopeType",
    "MenuType",
    "PermissionType",
    "ResourceType",
    # Unified Approval System - 统一审批系统
    "ApprovalTemplate",
    "ApprovalTemplateVersion",
    "ApprovalFlowDefinition",
    "ApprovalNodeDefinition",
    "ApprovalRoutingRule",
    "ApprovalInstance",
    "ApprovalTask",
    "ApprovalCarbonCopy",
    "ApprovalCountersignResult",
    "ApprovalActionLog",
    "ApprovalComment",
    "ApprovalDelegate",
    "ApprovalDelegateLog",
    # Strategy Management - BEM 战略管理
    "Strategy",
    "CSF",
    "KPI",
    "KPIHistory",
    "KPIDataSource",
    "AnnualKeyWork",
    "AnnualKeyWorkProjectLink",
    "DepartmentObjective",
    "PersonalKPI",
    "StrategyReview",
    "StrategyCalendarEvent",
    "StrategyComparison",
    # AI Knowledge Base
    "PresaleKnowledgeCase",
    "PresaleAIQA",
    # Report System
    "TimesheetReportTemplate",
    "ReportArchive",
    "ReportRecipient",
    "ReportTypeEnum",
    "OutputFormatEnum",
    "FrequencyEnum",
    "GeneratedByEnum",
    "ArchiveStatusEnum",
    "RecipientTypeEnum",
    "DeliveryMethodEnum",
    # Change Impact Analysis System
    "ChangeImpactAnalysis",
    "ChangeResponseSuggestion",
    # Project-Change (ECN) Integration
    "ProjectChangeImpact",
    # Purchase Intelligence System
    "PurchaseSuggestion",
    "SupplierQuotation",
    "SupplierPerformance",
    "PurchaseOrderTracking",
    # Inventory Tracking System
    "MaterialTransaction",
    "MaterialStock",
    "MaterialReservation",
    "StockCountTask",
    "StockCountDetail",
    "StockAdjustment",
    # Smart Shortage Alert System
    "ShortageAlertEnhanced",
    "ShortageHandlingPlan",
    "MaterialDemandForecast",
]

from app.models.project_delivery import (
    ProjectDeliverySchedule,
    ProjectDeliveryTask,
    ProjectDeliveryLongCyclePurchase,
    ProjectDeliveryMechanicalDesign,
    ProjectDeliveryChangeLog,
    ProjectDeliveryDependency,
)

# 行政管理（ADMIN-07 做实）
from app.models.admin_office import (  # noqa: E402,F401
    AdminAsset,
    AdminExpense,
    AdminSupply,
    AdminSupplyRequest,
    AdminVehicle,
    AdminVehicleRequest,
)

# AI 基建：后台任务与产出反馈（注册进 metadata，隔离测试库 create_all 需要）
from app.models.ai_feedback import AIOutputFeedback  # noqa: E402,F401
from app.models.ai_job import AIGenerationJob  # noqa: E402,F401

# OTD 智能体：阈值配置表 + 风险快照表（注册进 metadata，create_all 自动建表）
from app.models.otd_threshold_config import OtdThresholdConfig  # noqa: E402,F401
from app.models.otd_risk_snapshot import OTDRiskSnapshot  # noqa: E402,F401
from app.models.project_margin_snapshot import ProjectMarginSnapshot  # noqa: E402,F401
from app.models.margin_cost_redline import (  # noqa: E402,F401
    MarginCostRedlineDisposition,
    MarginCostRedlineThreshold,
)
from app.models.ipo_workpaper import (  # noqa: E402,F401
    IpoComplianceFinding,
    IpoWorkpaperPackage,
)

# 工程师排班：能力、任务占用、负载预警（注册进 metadata，冲突检测依赖）
from app.models.engineer_capacity import (  # noqa: E402,F401
    EngineerCapacity,
    EngineerTaskAssignment,
    WorkloadWarning,
)

# 现场调试：历史库中已有 field_* 表，注册模型后隔离测试库也能 create_all
from app.models.field_commissioning import (  # noqa: E402,F401
    FieldCheckin,
    FieldChecklistItem,
    FieldCommissioningKnowledge,
    FieldCustomerConfirmation,
    FieldIssue,
    FieldTask,
    FieldTimeExpense,
)
from app.models.payroll_cost import PayrollPeriod, PayrollRun, PayrollEvent, CostPosting, CostOrigin, PayrollAccess, LaborTimeLink, CostDocument  # noqa: E402,F401
from app.models.sod_access_review import (  # noqa: E402,F401
    SodAccessReviewCampaign,
    SodAccessReviewItem,
    SodConflictRule,
    SodExemptionRecord,
    SodHandoverAuditLog,
)

# 采购三单匹配（PO-入库-发票-应付付款），独立命名空间，隔离测试库 create_all 需要
from app.models.ap_three_way_match import (  # noqa: E402,F401
    ApMatchConfig,
    ApVendorInvoice,
    ApVendorInvoiceLine,
    ApMatchRecord,
    ApMatchVariance,
    ApExceptionApproval,
    ApPayableLedger,
    ApPaymentRequest,
    ApPaymentAllocation,

    )
# 供应商准入 / AVL（注册进 metadata，隔离测试库 create_all 需要）
from app.models.supplier_onboarding import (  # noqa: E402,F401
    SupplierOnboardingApplication,
    SupplierQualificationDoc,
    SupplierSampleReview,
    SupplierAvlEntry,
    SupplierOnboardingAuditLog,

    )
__all__.extend(
    [
        "SupplierOnboardingApplication",
        "SupplierQualificationDoc",
        "SupplierSampleReview",
        "SupplierAvlEntry",
        "SupplierOnboardingAuditLog",
    ]

    )
# 标准模块库（Phase 1 + Phase 2 门禁/基线 + Phase 3 M5 激励台账）
from app.models.standard_module import (  # noqa: E402,F401
    AiStandardModule,
    AiModuleVersion,
    AiModuleBomItem,
    AiModuleAvlItem,
    AiModuleAsset,
    AiModuleCandidate,
    ModuleUsage,
    ModuleUsageHistoryItem,
    ModuleIssueLink,
    ModuleCostAllocation,
    ModuleReuseGateSetting,
    ModuleSelectionBaseline,
    ModuleReuseOverrideRequest,
    REUSE_MODES,
    PUBLISHED_VERSION_STATUS,
)
from app.models.module_incentive import (  # noqa: E402,F401
    ModuleIncentiveRule,
    ModuleContributionLedger,
)
__all__.extend(
    [
        "AiStandardModule",
        "AiModuleVersion",
        "AiModuleBomItem",
        "AiModuleAvlItem",
        "AiModuleAsset",
        "AiModuleCandidate",
        "ModuleUsage",
        "ModuleUsageHistoryItem",
        "ModuleIssueLink",
        "ModuleCostAllocation",
        "ModuleReuseGateSetting",
        "ModuleSelectionBaseline",
        "ModuleReuseOverrideRequest",
        "REUSE_MODES",
        "PUBLISHED_VERSION_STATUS",
        "ModuleIncentiveRule",
        "ModuleContributionLedger",
    ]
)

# 长交期齐套红绿灯（独立模块，create_all / 多租户隔离依赖元数据注册）
from app.models.long_lead_kit import (  # noqa: E402,F401
    LongLeadKitConfig,
    LongLeadMaterialMark,
    LongLeadKitSnapshot,
    LongLeadBottleneckItem,
    LongLeadExpediteLog,
    LongLeadPromiseHistory,
    LongLeadAlternativePlan,
    LongLeadEarlyLock,
    LongLeadDisposition,

    )
# 设计评审门禁 + BOM 发布基线（独立模块，注册进 metadata 供 create_all）
from app.models.design_review_gate import DesignReviewGate, DesignReviewSignoff  # noqa: E402,F401
from app.models.bom_baseline import BomBaseline, BomBaselineItem  # noqa: E402,F401
from app.models.presale_budget_snapshot import (  # noqa: E402,F401
    ProjectPresaleBudgetSnapshot,
    ProjectPresaleBudgetSnapshotItem,
)
# F06 BOM 换版在途采购影响清单 + F05 ECN VO（独立模块注册进 metadata）
from app.models.bom_version_control import BomChangePurchaseImpact  # noqa: E402,F401
from app.models.ecn_variation_order import EcnVariationOrder, EcnVoAuditLog  # noqa: E402,F401

# 验收止损闭环：窝工留痕 / 烧钱预警 / 技术协议指标 / 超期催签
from app.models.acceptance_loss_prevention import (  # noqa: E402,F401
    AcceptanceLossTenantConfig,
    AcceptanceReminderLog,
    FatShipmentGateOverride,
    FieldCommissioningBurnAlert,
    FieldStandbyRecord,
    ProjectAcceptanceTerms,
    TechAgreementMetric,
)

# 车间装配联调 + 装箱发运签收闭环
from app.models.assembly_shipping import (  # noqa: E402,F401
    AssemblyBlocker,
    AssemblyCommissioningTask,
    ShipmentOrder,
    ShipmentPackingItem,
)

# 供应商交期质量绩效与 IPO 集中度核查（独立模块，create_all / 多租户隔离依赖元数据注册）
from app.models.supplier_performance import (  # noqa: E402,F401
    SupplierPerfProfile,
    SupplierPerfWeightConfig,
    SupplierPerfPeriodScore,
    )
from app.models.inventory_aging_impairment import (  # noqa: E402,F401
    InvAgingPolicy,
    InvAgingWorksheet,
    InvAgingLine,
    InvStaleItem,
    InvAgingAuditLog,
    InvStaleReuseReservation,
    InvStaleSkipJustification,
    )
from app.models.credit_aging_provision import (  # noqa: E402,F401
    CapCreditProfile,
    CapOverrideRequest,
    CapAuditLog,
    CapProvisionRate,
    CapIndividualProvision,
    CapProvisionWorksheet,
    CapProvisionWorksheetLine,
    CapCollectionRecord,
    )
from app.models.cashflow_risk import (  # noqa: E402,F401
    CfrTenantConfig,
    CfrCapitalOccupationSnapshot,
    CfrSpecialShipApproval,
    CfrCollectionFollowup,
    )
from app.models.enterprise_budget import (  # noqa: E402,F401
    EnterpriseBudgetPlan,
    EnterpriseBudgetLine,
    EnterpriseBudgetThreshold,
    EnterpriseBudgetReservation,
    EnterpriseBudgetAdjustment,
    EnterpriseBudgetAuditLog,
    )
from app.models.timesheet_cost_rd_bridge import LaborBurdenRate, TimesheetCostLedger  # noqa: E402,F401
from app.models.fat_sat_checklist import (  # noqa: E402,F401
    FatSatChecklistTemplate,
    FatSatChecklistTemplateItem,
    FatSatChecklistRun,
    FatSatChecklistResult,
    FatSatDefect,
    FatSatRelease,
    )
from app.models.equipment_calibration_depreciation import (  # noqa: E402,F401
    CalibrationAsset,
    CalibrationCertificate,
    CalibrationAuditLog,
    EquipmentMachineHour,
    DepreciationAllocation,
    DepreciationAllocationLine,
    )
from app.models.warranty_spare_profit import (  # noqa: E402,F401
    EquipmentWarrantyLedger,
    AfterSalesPaidQuote,
    AfterSalesPaidQuoteLine,
    MachineWearPart,
    WearPartRepurchaseReminder,
    )
from app.models.cross_project_transfer_bridge import (  # noqa: E402,F401
    ProjectMaterialHolding,
    CrossProjectTransferOrder,
    CrossProjectReturnOrder,
    CrossProjectTransferAudit,
    )
from app.models.capacity_load_loop import (  # noqa: E402,F401
    CapacityDisciplineProfile,
    CapacityWeeklyAvailability,
    CapacityWeekAllocation,
    CapacityConflictRecord,
    CapacityStaffingRequest,
    CapacityStaffingAudit,
    )
from app.models.quality_mrb_claim_bridge import (  # noqa: E402,F401
    QualityNcr,
    QualityIsolationLot,
    QualityMrbDecision,
    QualityDownstreamDoc,
    SupplierQualityClaim,
    QualityCostEntry,

    )
from app.models.outsourcing_iqc import (  # noqa: E402,F401
    OutsourcingMachiningTrack,
    OutsourcingMachiningStageLog,
    OutsourcingIqcInspection,
    OutsourcingIqcDisposition,
    OutsourcingVendorPerfScore,
)
# 研发税务辅助账：立项结题 / 工时占比 / 知识产权 / 加计扣除（独立命名空间）
from app.models.rd_tax_ledger import (  # noqa: E402,F401
    RdTaxConfig,
    RdTaxProject,
    RdTaxMilestoneReview,
    RdTaxPersonnelHours,
    RdTaxIpAsset,
    RdTaxExpenseEntry,
    )
from app.models.sales_expense_compliance import (  # noqa: E402,F401
    SalesExpenseClaim,
    SalesExpenseRedlineHit,
    SalesExpenseAuditLog,
    SalesExpenseComplianceRule,
    )
from app.models.contract_seal_guard import (  # noqa: E402,F401
    CsgSealAsset,
    CsgContractCase,
    CsgCountersignNode,
    CsgSealApplication,
    CsgSealUsageLog,
    CsgEvidenceFile,
    CsgAuditEvent,

    )
# 采购三方比价门禁与历史价格公允性（独立模块，create_all / 多租户隔离依赖元数据注册）
from app.models.procurement_price_fairness import (  # noqa: E402,F401
    PpfConfig,
    PpfRfq,
    PpfQuote,
    PpfHistoryPrice,
    PpfApproval,
    PpfAuditLog,
    )
from app.models.period_closing import AccountingPeriod, PeriodClosingChecklistItem, PeriodClosingAuditLog, GlVoucher, GlVoucherLine, PeriodAdjustmentEntry  # noqa: E402,F401

# 飞书通知集成 + 标准财务凭证导出
from app.models.feishu_integration import (  # noqa: E402,F401
    FeishuTenantSettings,
    FeishuSendLog,
)
from app.models.finance_voucher_export import (  # noqa: E402,F401
    FinanceAccountMapping,
    FinanceVoucherExportBatch,
    FinanceVoucherExportSettings,
)
from app.models.voucher_evidence import (  # noqa: E402,F401
    VoucherExternalEvidence,
    VoucherEvidenceMatch,
)
from app.models.erp_connector import (  # noqa: E402,F401
    ErpConnectorConfig,
    ErpMasterMapping,
    ErpSyncBatch,
    ErpCleanedRecord,
    ErpCleaningError,
    ErpRdComplianceAlert,
)

# 发出商品台账与存货盘点/函证（独立模块，注册进 metadata）
from app.models.shipped_goods_audit import (  # noqa: E402,F401
    ShippedGoodsLedger,
    ConfirmationCampaign,
    ConfirmationLetter,
    SgaStockCountTask,
    SgaStockCountLine,
    SgaStockCountVariance,
    SgaStockCountApprovalLog,
    )
from app.models.ipo_inventory_compliance import (  # noqa: E402,F401
    IpoInventoryTenantConfig,
    IpoInventoryAuditSnapshot,
    IpoInventoryAuditFinding,
    IpoStocktakeVariance,
)
from app.models.workshop_material_cost_bridge import (  # noqa: E402,F401
    WmcBomQuota,
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
    WmcOverIssue,
    WmcCostPosting,
    WmcCostTrace,
    WmcAuditEvent,
    )
from app.models.project_profit_accounting import (  # noqa: E402,F401
    WarrantyProvisionRateConfig,
    WarrantyProvisionLedger,
    ProjectPostAcceptanceExpense,
    ProjectPeriodExpenseAllocation,
    AllocationSchemeSetting,
    AllocationSchemeAuditLog,
    CommonPeriodExpensePool,
    ProjectProfitSnapshot,

    )
from app.models.project_post_mortem import ProjectPostMortem  # noqa: E402,F401
# 北交所 IPO 研发成本硬隔离（ZG-088/145/146/160/161）
from app.models.rd_cost_isolation import (  # noqa: E402,F401
    RdAttendanceRecord,
    RdBoundaryInterceptLog,
    RdContractBoundaryRule,
    RdExpenseReclassification,
    RdProjectClassification,
    RdTechSpinoffApproval,
    RdTimesheetAttendanceException,
    RdTimesheetComplianceCheck,
    RdTimesheetKeywordRule,
    )
from app.models.itgc_group_consolidation import (  # noqa: E402,F401
    ItgcChangeRequest,
    ItgcBackupDrill,
    ItgcPrivilegedOp,
    ItgcControlAssessment,
    InventoryGlReconciliation,
    FxBankReconciliation,
    GroupConsolidationElimination,
    FinancialReportChecklist,
)
from app.models.fixed_asset_lifecycle import (  # noqa: E402,F401
    FixedAssetPolicy,
    FixedAsset,
    FixedAssetDepreciationRun,
    FixedAssetDepreciationLine,
    FixedAssetInventory,
    FixedAssetInventoryLine,
    FixedAssetDisposal,
    PrototypeAssetConversion,
)

# 北交所 IPO 内控：关联方及关联交易管控 + 母子公司资金往来红线（ZG-123~129、ZG-157）
from app.models.related_party_control import (  # noqa: E402,F401
    FundOccupationAlert,
    IntercompanyFundLedger,
    RelatedParty,
    RelatedPartyAuditLog,
    RelatedPartyControlConfig,
    RelatedPartyReview,
    RelatedPartyTransaction,
)

# 验收合规存证与带条件尾款（北交所 IPO 收入截止性）
from app.models.acceptance_compliance import (  # noqa: E402,F401
    AcceptanceComplianceEvidence,
    ConditionalAcceptanceRelease,
    ConditionalAcceptanceItem,
    AcceptanceComplianceAuditLog,
)

# AI 文档识别及证据关联
from app.models.ai_evidence import (  # noqa: E402,F401
    AiEvidenceDocument,
    AiEvidenceLink,
    AiEvidenceAuditLog,
)

# 外部中介只读审计授权
from app.models.external_audit import (  # noqa: E402,F401
    ExternalAuditGrant,
    ExternalAuditAccessLog,
)

# IPO 收入确认规则引擎 / 先备货后签合同 / 六单穿行
from app.models.revenue_compliance import (  # noqa: E402,F401
    RevenueRecognitionRule,
    RevenueRecognitionRecord,
    PreContractStockingRecord,
)

__all__.extend(
    [
        "EngineerCapacity",
        "EngineerTaskAssignment",
        "WorkloadWarning",
        "FieldTask",
        "FieldCheckin",
        "FieldIssue",
        "FieldChecklistItem",
        "FieldTimeExpense",
        "FieldCustomerConfirmation",
        "FieldCommissioningKnowledge",
        "SodConflictRule",
        "SodExemptionRecord",
        "SodAccessReviewCampaign",
        "SodAccessReviewItem",
        "SodHandoverAuditLog",
        "AcceptanceComplianceEvidence",
        "ConditionalAcceptanceRelease",
        "ConditionalAcceptanceItem",
        "AcceptanceComplianceAuditLog",
        "AiEvidenceDocument",
        "AiEvidenceLink",
        "AiEvidenceAuditLog",
        "ExternalAuditGrant",
        "ExternalAuditAccessLog",
        "RevenueRecognitionRule",
        "RevenueRecognitionRecord",
        "PreContractStockingRecord",
        "LongLeadKitConfig",
        "LongLeadMaterialMark",
        "LongLeadKitSnapshot",
        "LongLeadBottleneckItem",
        "LongLeadExpediteLog",
        "LongLeadPromiseHistory",
        "LongLeadAlternativePlan",
        "LongLeadEarlyLock",
        "LongLeadDisposition",
        "AssemblyCommissioningTask",
        "AssemblyBlocker",
        "ShipmentOrder",
        "ShipmentPackingItem",
        "DesignReviewGate",
        "DesignReviewSignoff",
        "BomBaseline",
        "BomBaselineItem",
        "ProjectPresaleBudgetSnapshot",
        "ProjectPresaleBudgetSnapshotItem",
        "BomChangePurchaseImpact",
        "EcnVariationOrder",
        "EcnVoAuditLog",
        "SupplierPerfProfile",
        "SupplierPerfWeightConfig",
        "SupplierPerfPeriodScore",
        "EnterpriseBudgetPlan",
        "EnterpriseBudgetLine",
        "EnterpriseBudgetThreshold",
        "EnterpriseBudgetReservation",
        "EnterpriseBudgetAdjustment",
        "EnterpriseBudgetAuditLog",
        "CalibrationAsset",
        "CalibrationCertificate",
        "CalibrationAuditLog",
        "EquipmentMachineHour",
        "DepreciationAllocation",
        "DepreciationAllocationLine",
        "EquipmentWarrantyLedger",
        "AfterSalesPaidQuote",
        "AfterSalesPaidQuoteLine",
        "MachineWearPart",
        "WearPartRepurchaseReminder",
        "ProjectMaterialHolding",
        "CrossProjectTransferOrder",
        "CrossProjectReturnOrder",
        "CrossProjectTransferAudit",
        "RdTaxConfig",
        "RdTaxProject",
        "RdTaxMilestoneReview",
        "RdTaxPersonnelHours",
        "RdTaxIpAsset",
        "RdTaxExpenseEntry",
        "SalesExpenseClaim",
        "SalesExpenseRedlineHit",
        "SalesExpenseAuditLog",
        "SalesExpenseComplianceRule",
        "PpfConfig",
        "PpfRfq",
        "PpfQuote",
        "PpfHistoryPrice",
        "PpfApproval",
        "PpfAuditLog",
        "WmcBomQuota",
        "WmcIssue",
        "WmcIssueLine",
        "WmcReturn",
        "WmcReturnLine",
        "WmcOverIssue",
        "WmcCostPosting",
        "WmcCostTrace",
        "WmcAuditEvent",
        "WarrantyProvisionRateConfig",
        "WarrantyProvisionLedger",
        "ProjectPostAcceptanceExpense",
        "ProjectPeriodExpenseAllocation",
        "AllocationSchemeSetting",
        "AllocationSchemeAuditLog",
        "CommonPeriodExpensePool",
        "ProjectProfitSnapshot",
        "ProjectPostMortem",
        "ItgcChangeRequest",
        "ItgcBackupDrill",
        "ItgcPrivilegedOp",
        "ItgcControlAssessment",
        "InventoryGlReconciliation",
        "FxBankReconciliation",
        "GroupConsolidationElimination",
        "FinancialReportChecklist",
        "FixedAssetPolicy",
        "FixedAsset",
        "FixedAssetDepreciationRun",
        "FixedAssetDepreciationLine",
        "FixedAssetInventory",
        "FixedAssetInventoryLine",
        "FixedAssetDisposal",
        "PrototypeAssetConversion",
        "RelatedParty",
        "RelatedPartyReview",
        "RelatedPartyAuditLog",
        "RelatedPartyTransaction",
        "IntercompanyFundLedger",
        "FundOccupationAlert",
        "RelatedPartyControlConfig",
        "FeishuTenantSettings",
        "FeishuSendLog",
        "FinanceAccountMapping",
        "FinanceVoucherExportBatch",
        "FinanceVoucherExportSettings",
        "ErpConnectorConfig",
        "ErpMasterMapping",
        "ErpSyncBatch",
        "ErpCleanedRecord",
        "ErpCleaningError",
        "ErpRdComplianceAlert",
    ]
)

try:
    from app.models.base import _ensure_sqlite_schema, get_engine

    _engine = get_engine()
    if str(_engine.url).startswith("sqlite"):
        _ensure_sqlite_schema(_engine)
except Exception:
    import logging

    logging.getLogger(__name__).debug("SQLite 模型导出后 schema 补丁跳过", exc_info=True)


# ---- P2 模块化：presale 模型已迁至 app/modules/presale/models ----
# 为避免 exports 聚合层与模块包的 import 循环，这里用 PEP 562 惰性提供，
# `from app.models import PresaleSolution` 等旧用法不受影响。
_PRESALE_LAZY = {
    "PresaleAISolutionTemplate",
    "PresaleCustomerTechProfile",
    "PresaleSolution",
    "PresaleSolutionCost",
    "PresaleSolutionTemplate",
    "PresaleSupportTicket",
    "PresaleTenderRecord",
    "PresaleTicketDeliverable",
    "PresaleTicketProgress",
    "PresaleWorkload",
}


def __getattr__(name):
    if name in _PRESALE_LAZY:
        from app.modules.presale import models as _presale_models
        # 旧别名：PresaleAISolutionTemplate 即模块包内的 PresaleSolutionTemplate
        target = "PresaleSolutionTemplate" if name == "PresaleAISolutionTemplate" else name
        return getattr(_presale_models, target)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
