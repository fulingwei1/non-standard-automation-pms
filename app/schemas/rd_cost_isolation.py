# -*- coding: utf-8 -*-
"""北交所 IPO 研发成本硬隔离 Schema（ZG-088/145/146/160/161）"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- 边界规则 ----------
class BoundaryRuleCreate(BaseModel):
    rule_code: str = Field(..., max_length=40)
    rule_name: str = Field(..., max_length=100)
    project_type: str = Field(..., description="PLATFORM_RD|CUSTOMER_CUSTOMIZED")
    rd_expense_accounts: str = Field(default="6604/5301", max_length=64)
    contract_cost_accounts: str = Field(default="1471/5001", max_length=64)
    description: Optional[str] = None
    is_active: bool = True


class BoundaryRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    rule_code: str
    rule_name: str
    project_type: str
    rd_expense_accounts: str
    contract_cost_accounts: str
    description: Optional[str] = None
    is_active: bool
    created_at: Optional[datetime] = None


# ---------- 项目分类 ----------
class ProjectClassificationCreate(BaseModel):
    rd_project_id: Optional[int] = None
    project_code: str = Field(..., max_length=40)
    project_name: str = Field(..., max_length=200)
    classification: str = Field(..., description="PLATFORM_RD|CUSTOMER_CUSTOMIZED")
    order_signed_at: Optional[datetime] = None
    contract_cutoff_date: Optional[date] = None
    linked_sales_order_no: Optional[str] = None
    linked_contract_no: Optional[str] = None
    boundary_rule_id: Optional[int] = None
    notes: Optional[str] = None


class ProjectClassificationUpdate(BaseModel):
    project_name: Optional[str] = None
    classification: Optional[str] = None
    order_signed_at: Optional[datetime] = None
    contract_cutoff_date: Optional[date] = None
    linked_sales_order_no: Optional[str] = None
    linked_contract_no: Optional[str] = None
    boundary_rule_id: Optional[int] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class ProjectClassificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    rd_project_id: Optional[int] = None
    project_code: str
    project_name: str
    classification: str
    order_signed_at: Optional[datetime] = None
    contract_cutoff_date: Optional[date] = None
    linked_sales_order_no: Optional[str] = None
    linked_contract_no: Optional[str] = None
    boundary_rule_id: Optional[int] = None
    status: str
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


# ---------- 硬拦截 ----------
class CostPostingAttempt(BaseModel):
    """尝试归集到研发费用的入账请求"""

    project_code: str
    attempt_type: str = Field(..., description="TIMESHEET|MATERIAL|OUTSOURCING|EXPENSE")
    amount: Decimal = Field(..., ge=0)
    attempted_account: str = Field(default="6604", description="拟入账科目")
    attempt_at: Optional[datetime] = None
    source_ref: Optional[str] = None
    description: Optional[str] = None
    spinoff_approval_id: Optional[int] = Field(
        default=None, description="已批准的共性技术剥离审批单ID"
    )


class InterceptResult(BaseModel):
    allowed: bool
    intercepted: bool
    message: str
    forced_account: Optional[str] = None
    log_id: Optional[int] = None
    requires_spinoff_approval: bool = False


class InterceptLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    classification_id: int
    attempt_type: str
    attempt_at: datetime
    amount: Decimal
    attempted_account: str
    forced_account: str
    source_ref: Optional[str] = None
    description: Optional[str] = None
    actor_user_id: Optional[int] = None
    is_immutable: bool


# ---------- 共性技术剥离 ----------
class SpinoffApprovalCreate(BaseModel):
    classification_id: int
    title: str = Field(..., max_length=200)
    technical_review_basis: str
    finance_review_notes: Optional[str] = None
    amount: Decimal = Field(default=Decimal("0"), ge=0)


class SpinoffApprovalAction(BaseModel):
    finance_review_notes: Optional[str] = None


class SpinoffApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    classification_id: int
    title: str
    technical_review_basis: str
    finance_review_notes: Optional[str] = None
    amount: Decimal
    status: str
    submitted_by: Optional[int] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


# ---------- 工时敏感词 ----------
class KeywordRuleCreate(BaseModel):
    keyword: str = Field(..., max_length=50)
    category: str = Field(default="NON_RD", max_length=40)
    target_reclass: str = Field(default="CONTRACT_FULFILLMENT", max_length=40)
    is_active: bool = True


class KeywordRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    keyword: str
    category: str
    target_reclass: str
    is_active: bool
    is_builtin: bool


class TimesheetScanItem(BaseModel):
    timesheet_ref: str
    employee_name: Optional[str] = None
    work_date: Optional[date] = None
    hours: Decimal = Field(default=Decimal("0"), ge=0)
    description: str = ""
    original_account: str = "6604"


class TimesheetScanRequest(BaseModel):
    items: List[TimesheetScanItem]


class TimesheetComplianceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    timesheet_ref: str
    employee_name: Optional[str] = None
    work_date: Optional[date] = None
    hours: Decimal
    description: Optional[str] = None
    hit_keywords: Optional[str] = None
    original_account: str
    suggested_reclass: Optional[str] = None
    status: str
    v1_snapshot: Optional[str] = None
    v2_snapshot: Optional[str] = None
    cleaned_at: Optional[datetime] = None


class TimesheetCleanRequest(BaseModel):
    check_ids: List[int]
    action: str = Field(..., description="EXCLUDE|RECLASSIFY")
    target_reclass: Optional[str] = Field(
        default=None,
        description="CONTRACT_FULFILLMENT|SELLING|ADMIN|MANUFACTURING",
    )


# ---------- 差旅/报销重分类 ----------
class ExpenseReclassCreate(BaseModel):
    expense_ref: str = Field(..., max_length=64)
    employee_name: Optional[str] = None
    expense_date: Optional[date] = None
    amount: Decimal = Field(..., ge=0)
    expense_type: str = Field(default="TRAVEL", description="TRAVEL|REIMBURSEMENT")
    original_account: str = Field(..., max_length=32)
    expense_nature: str = Field(
        ...,
        description="PURE_RD|CUSTOMER_DELIVERY|MISMATCH_TO_PROD|MISMATCH_TO_RD",
    )
    notes: Optional[str] = None


class ExpenseReclassAction(BaseModel):
    action: str = Field(..., description="RECLASSIFY|DISMISS")
    notes: Optional[str] = None


class ExpenseReclassResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    expense_ref: str
    employee_name: Optional[str] = None
    expense_date: Optional[date] = None
    amount: Decimal
    expense_type: str
    original_account: str
    expense_nature: str
    suggested_debit_account: Optional[str] = None
    suggested_credit_account: Optional[str] = None
    journal_suggestion: Optional[str] = None
    status: str
    before_rd_amount: Optional[Decimal] = None
    after_rd_amount: Optional[Decimal] = None
    notes: Optional[str] = None
    processed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


# ---------- 看板 / 导出 ----------
class ComplianceDashboard(BaseModel):
    intercept_count: int = 0
    intercept_amount: Decimal = Decimal("0")
    timesheet_hit_count: int = 0
    timesheet_scanned_count: int = 0
    timesheet_hit_rate: float = 0.0
    timesheet_cleaned_count: int = 0
    expense_pending_count: int = 0
    expense_reclass_amount: Decimal = Decimal("0")
    rd_expense_before: Decimal = Decimal("0")
    rd_expense_after: Decimal = Decimal("0")
    rd_expense_rate_delta_pct: float = 0.0
    customized_project_count: int = 0
    platform_rd_project_count: int = 0
    pending_spinoff_count: int = 0


class AuditExportPayload(BaseModel):
    exported_at: datetime
    tenant_id: int
    dashboard: ComplianceDashboard
    intercept_logs: List[Dict[str, Any]]
    timesheet_checks: List[Dict[str, Any]]
    expense_reclassifications: List[Dict[str, Any]]
    classifications: List[Dict[str, Any]]


# ---------- 考勤-工时交叉硬校验 ----------
class AttendanceImportItem(BaseModel):
    user_id: int
    attendance_date: date
    employee_name: Optional[str] = None
    department_id: Optional[int] = None
    clock_in_at: Optional[datetime] = None
    clock_out_at: Optional[datetime] = None
    effective_work_hours: Decimal = Field(default=Decimal("8"), ge=0)
    overtime_hours: Decimal = Field(default=Decimal("0"), ge=0)
    status: str = Field(
        default="NORMAL",
        description="NORMAL|LEAVE|HALF_LEAVE|ABSENT|BUSINESS_TRIP|OVERTIME",
    )
    notes: Optional[str] = None


class AttendanceImportRequest(BaseModel):
    items: List[AttendanceImportItem]
    source: str = Field(default="MANUAL", description="MANUAL|CSV_IMPORT|FEISHU_SYNC")


class AttendanceImportResult(BaseModel):
    created: int = 0
    updated: int = 0
    total: int = 0


class AttendanceRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    user_id: int
    attendance_date: date
    employee_name: Optional[str] = None
    department_id: Optional[int] = None
    clock_in_at: Optional[datetime] = None
    clock_out_at: Optional[datetime] = None
    effective_work_hours: Decimal
    overtime_hours: Decimal
    status: str
    source: str
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class AttendanceCrossCheckRequest(BaseModel):
    user_id: int
    work_date: date
    hours: Decimal = Field(..., ge=0)
    exclude_timesheet_id: Optional[int] = None


class AttendanceCrossCheckResult(BaseModel):
    allowed: bool
    blocked: bool
    severity: Optional[str] = None
    rule_code: Optional[str] = None
    message: str
    attendance_status: Optional[str] = None
    rd_hours: Optional[Decimal] = None
    effective_cap: Optional[Decimal] = None
    exception_id: Optional[int] = None


class AttendanceExceptionCreate(BaseModel):
    user_id: int
    attendance_date: date
    reason: str
    exception_type: str = Field(
        default="OTHER",
        description="ON_SITE|FORGOT_CLOCK|BUSINESS_TRIP|OTHER",
    )
    timesheet_ref: Optional[str] = None
    rd_project_id: Optional[int] = None
    requested_hours: Optional[Decimal] = Field(default=None, ge=0)


class AttendanceExceptionAction(BaseModel):
    approval_notes: Optional[str] = None


class AttendanceExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    user_id: int
    attendance_date: date
    timesheet_ref: Optional[str] = None
    rd_project_id: Optional[int] = None
    exception_type: str
    reason: str
    requested_hours: Optional[Decimal] = None
    status: str
    requested_by: int
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    approval_notes: Optional[str] = None
    created_at: Optional[datetime] = None


class AttendanceConsistencyRow(BaseModel):
    user_id: int
    employee_name: Optional[str] = None
    department_id: Optional[int] = None
    department_source: Literal["ATTENDANCE", "TIMESHEET", "UNRESOLVED"]
    attendance_date: date
    attendance_status: Optional[str] = None
    attendance_hours: Optional[Decimal]
    rd_hours: Decimal
    diff_hours: Optional[Decimal]
    verification_status: Literal[
        "PASS", "ANOMALY", "PENDING", "APPROVED_EXCEPTION", "NOT_APPLICABLE"
    ]
    verification_note: Optional[str] = None
    anomaly_reasons: List[str] = Field(default_factory=list)
    has_approved_exception: bool = False


class AttendanceVerificationSummary(BaseModel):
    # Denominator: employee-days with in-scope R&D timesheets, not attendance-only days.
    total_count: int
    checked_count: int
    pass_count: int
    anomaly_count: int
    pending_count: int
    approved_exception_count: int
    coverage_rate: Optional[float]  # checked / total; null for no R&D data
    pass_rate: Optional[float]  # strict passes / checked; null without evidence


class AttendanceConsistencyReport(AttendanceVerificationSummary):
    year: int
    month: int
    department_id: Optional[int] = None
    rd_project_id: Optional[int] = None
    attendance_hours_total: Optional[Decimal]  # sum of available attendance records only
    attendance_hours_total_is_partial: bool
    rd_hours_total: Decimal
    diff_hours_total: Optional[Decimal]
    exception_count: int
    exception_approval_rate: float
    rows: List[AttendanceConsistencyRow]


class AttendanceMonthlyKpi(AttendanceVerificationSummary):
    year: int
    month: int
    blocked_rule_hint: str
    pending_exception_count: int
    exception_approval_rate: float
