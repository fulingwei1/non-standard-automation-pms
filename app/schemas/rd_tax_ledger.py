# -*- coding: utf-8 -*-
"""研发税务辅助账 Schema（rd_tax_ledger）。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import TimestampSchema


# ---------- Config ----------


class RdTaxConfigUpdate(BaseModel):
    full_time_ratio_threshold: Optional[Decimal] = Field(
        None, ge=0, le=100, description="专职研发工时占比阈值(%)"
    )
    other_expense_cap_ratio: Optional[Decimal] = Field(
        None, ge=0, le=100, description="其他相关费用上限占比(%)"
    )
    remark: Optional[str] = None


class RdTaxConfigResponse(TimestampSchema):
    id: int
    tenant_id: int
    full_time_ratio_threshold: Decimal
    other_expense_cap_ratio: Decimal
    is_active: bool = True
    remark: Optional[str] = None

    class Config:
        from_attributes = True


# ---------- Project ----------


class RdTaxProjectCreate(BaseModel):
    initiation_no: str = Field(..., min_length=1, max_length=50)
    project_name: str = Field(..., min_length=1, max_length=200)
    research_goal: Optional[str] = None
    research_content: Optional[str] = None
    budget_amount: Decimal = Field(default=Decimal("0"), ge=0)
    planned_start_date: date
    planned_end_date: date
    project_manager_id: Optional[int] = None
    project_manager_name: Optional[str] = None


class RdTaxProjectUpdate(BaseModel):
    project_name: Optional[str] = Field(None, min_length=1, max_length=200)
    research_goal: Optional[str] = None
    research_content: Optional[str] = None
    budget_amount: Optional[Decimal] = Field(None, ge=0)
    planned_start_date: Optional[date] = None
    planned_end_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    actual_end_date: Optional[date] = None
    project_manager_id: Optional[int] = None
    project_manager_name: Optional[str] = None


class RdTaxProjectApprove(BaseModel):
    approved: bool = True
    comment: Optional[str] = None


class RdTaxProjectClose(BaseModel):
    closure_result: Optional[str] = None
    closure_failure_reason: Optional[str] = None
    terminated: bool = False


class RdTaxProjectResponse(TimestampSchema):
    id: int
    tenant_id: int
    initiation_no: str
    project_name: str
    research_goal: Optional[str] = None
    research_content: Optional[str] = None
    budget_amount: Decimal = Decimal("0")
    planned_start_date: date
    planned_end_date: date
    actual_start_date: Optional[date] = None
    actual_end_date: Optional[date] = None
    project_manager_id: Optional[int] = None
    project_manager_name: Optional[str] = None
    approval_status: str = "PENDING"
    approval_comment: Optional[str] = None
    approved_at: Optional[datetime] = None
    status: str = "DRAFT"
    closure_result: Optional[str] = None
    closure_failure_reason: Optional[str] = None
    closed_at: Optional[datetime] = None
    is_active: bool = True

    class Config:
        from_attributes = True


# ---------- Milestone ----------


class RdTaxMilestoneCreate(BaseModel):
    review_type: str = Field(..., description="SCHEME/PROTOTYPE/TEST")
    review_date: date
    conclusion: str = Field(..., description="PASS/CONDITIONAL/FAIL")
    summary: Optional[str] = None
    attachment_list: Optional[List[Dict[str, Any]]] = None
    reviewer_name: Optional[str] = None


class RdTaxMilestoneResponse(TimestampSchema):
    id: int
    tenant_id: int
    project_id: int
    review_type: str
    review_date: date
    conclusion: str
    summary: Optional[str] = None
    attachment_list: Optional[List[Dict[str, Any]]] = None
    reviewer_name: Optional[str] = None

    class Config:
        from_attributes = True


# ---------- Personnel ----------


class RdTaxPersonnelHoursCreate(BaseModel):
    user_id: int
    employee_name: str = Field(..., min_length=1, max_length=50)
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(0, ge=0, le=12, description="1-12 月度；0=年度汇总")
    rd_hours: Decimal = Field(..., ge=0)
    total_hours: Decimal = Field(..., ge=0)


class RdTaxPersonnelHoursResponse(TimestampSchema):
    id: int
    tenant_id: int
    user_id: int
    employee_name: str
    year: int
    month: int = 0
    rd_hours: Decimal
    total_hours: Decimal
    rd_ratio: Decimal
    is_full_time: bool
    mix_warning: bool
    warning_reason: Optional[str] = None

    class Config:
        from_attributes = True


# ---------- IP ----------


class RdTaxIpAssetCreate(BaseModel):
    ip_type: str = Field(..., description="INVENTION/UTILITY/DESIGN/SOFTWARE")
    title: str = Field(..., min_length=1, max_length=200)
    application_no: Optional[str] = None
    grant_no: Optional[str] = None
    application_date: Optional[date] = None
    grant_date: Optional[date] = None
    inventors: Optional[str] = None
    legal_status: str = "PENDING"
    project_id: Optional[int] = None
    linked_product: Optional[str] = None
    linked_contract_no: Optional[str] = None
    core_tech_revenue: Decimal = Field(default=Decimal("0"), ge=0)
    is_core_technology: bool = False
    remark: Optional[str] = None


class RdTaxIpAssetUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    application_no: Optional[str] = None
    grant_no: Optional[str] = None
    application_date: Optional[date] = None
    grant_date: Optional[date] = None
    inventors: Optional[str] = None
    legal_status: Optional[str] = None
    project_id: Optional[int] = None
    linked_product: Optional[str] = None
    linked_contract_no: Optional[str] = None
    core_tech_revenue: Optional[Decimal] = Field(None, ge=0)
    is_core_technology: Optional[bool] = None
    remark: Optional[str] = None


class RdTaxIpAssetResponse(TimestampSchema):
    id: int
    tenant_id: int
    ip_type: str
    title: str
    application_no: Optional[str] = None
    grant_no: Optional[str] = None
    application_date: Optional[date] = None
    grant_date: Optional[date] = None
    inventors: Optional[str] = None
    legal_status: str = "PENDING"
    project_id: Optional[int] = None
    linked_product: Optional[str] = None
    linked_contract_no: Optional[str] = None
    core_tech_revenue: Decimal = Decimal("0")
    is_core_technology: bool = False
    remark: Optional[str] = None
    is_active: bool = True

    class Config:
        from_attributes = True


class RdTaxCoreTechRatioView(BaseModel):
    fiscal_year: int
    total_core_tech_revenue: Decimal
    total_ip_count: int
    core_tech_ip_count: int
    items: List[RdTaxIpAssetResponse]


# ---------- Expense ----------


class RdTaxExpenseCreate(BaseModel):
    project_id: int
    fiscal_year: int = Field(..., ge=2000, le=2100)
    expense_date: date
    category: str = Field(
        ...,
        description="PERSONNEL/DIRECT_INPUT/DEPRECIATION/INTANGIBLE_AMORT/DESIGN/OTHER",
    )
    amount: Decimal = Field(..., ge=0)
    deductible_amount: Optional[Decimal] = Field(None, ge=0)
    description: Optional[str] = None
    voucher_no: Optional[str] = None


class RdTaxExpenseResponse(TimestampSchema):
    id: int
    tenant_id: int
    project_id: int
    fiscal_year: int
    expense_date: date
    category: str
    amount: Decimal
    deductible_amount: Decimal
    description: Optional[str] = None
    voucher_no: Optional[str] = None
    is_active: bool = True

    class Config:
        from_attributes = True


class RdTaxLedgerCategorySummary(BaseModel):
    category: str
    category_label: str
    amount: Decimal
    deductible_amount: Decimal


class RdTaxLedgerProjectSummary(BaseModel):
    project_id: int
    initiation_no: str
    project_name: str
    categories: List[RdTaxLedgerCategorySummary]
    total_amount: Decimal
    total_deductible: Decimal
    other_cap_ok: bool
    other_cap_message: Optional[str] = None


class RdTaxAuxiliaryLedgerPreview(BaseModel):
    fiscal_year: int
    projects: List[RdTaxLedgerProjectSummary]
    grand_total_amount: Decimal
    grand_total_deductible: Decimal
    other_cap_ratio: Decimal


class RdTaxDashboardSummary(BaseModel):
    project_total: int
    project_in_progress: int
    project_closed: int
    mix_warning_count: int
    full_time_count: int
    ip_total: int
    ip_granted: int
    expense_year_total: Decimal
