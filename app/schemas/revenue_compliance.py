# -*- coding: utf-8 -*-
"""收入合规 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class RuleUpsert(BaseModel):
    id: Optional[int] = None
    contract_id: Optional[int] = None
    project_id: Optional[int] = None
    business_type: str = "NON_STANDARD_EQUIPMENT"
    recognition_mode: str = "FINAL_ACCEPTANCE"
    milestone_splits_json: Optional[Any] = None
    over_time_basis: Optional[str] = "PROJECT_PROGRESS"
    amount_variance_threshold: Optional[Decimal] = None
    is_active: bool = True
    remark: Optional[str] = None


class RuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    rule_no: str
    contract_id: Optional[int] = None
    project_id: Optional[int] = None
    business_type: str
    recognition_mode: str
    milestone_splits_json: Optional[str] = None
    over_time_basis: Optional[str] = None
    amount_variance_threshold: Decimal
    is_active: bool
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RecognitionCreate(BaseModel):
    contract_id: int
    recognized_amount: Decimal = Field(..., description="不含税确认金额")
    recognized_date: Optional[date] = None
    project_id: Optional[int] = None
    recognition_mode: Optional[str] = None
    milestone_name: Optional[str] = None
    progress_pct: Optional[Decimal] = None
    recognition_basis: Optional[str] = None
    auto_confirm: bool = False


class RecognitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    record_no: str
    rule_id: Optional[int] = None
    contract_id: int
    project_id: Optional[int] = None
    recognition_mode: str
    recognized_amount: Decimal
    recognized_amount_tax: Decimal
    recognized_amount_gross: Decimal
    recognized_date: date
    recognition_basis: Optional[str] = None
    milestone_name: Optional[str] = None
    progress_pct: Optional[Decimal] = None
    status: str
    precondition_passed: bool
    precondition_detail: Optional[str] = None
    cutoff_risk_flag: Optional[str] = None
    block_reason: Optional[str] = None
    voucher_batch_no: Optional[str] = None
    created_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None


class PreconditionCheckRequest(BaseModel):
    contract_id: int
    recognition_mode: str
    project_id: Optional[int] = None
    milestone_name: Optional[str] = None
    progress_pct: Optional[Decimal] = None
    rule_id: Optional[int] = None


class StockingCreate(BaseModel):
    special_reason: str
    estimated_amount: Decimal
    approver_id: int
    expected_contract_date: date
    first_action_date: Optional[date] = None
    project_id: Optional[int] = None
    opportunity_id: Optional[int] = None
    trigger_type: str = "STOCKING"
    trigger_ref: Optional[str] = None
    remark: Optional[str] = None


class StockingApprove(BaseModel):
    note: Optional[str] = None


class StockingLinkContract(BaseModel):
    contract_id: int
    actual_contract_date: Optional[date] = None


class StockingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    stocking_no: str
    project_id: Optional[int] = None
    opportunity_id: Optional[int] = None
    contract_id: Optional[int] = None
    trigger_type: str
    trigger_ref: Optional[str] = None
    first_action_date: date
    estimated_amount: Decimal
    special_reason: str
    applicant_id: int
    approver_id: int
    approved_at: Optional[datetime] = None
    expected_contract_date: date
    actual_contract_date: Optional[date] = None
    days_to_contract: Optional[int] = None
    status: str
    is_overdue: bool
    revenue_blocked: bool
    remark: Optional[str] = None
    created_at: Optional[datetime] = None


class DashboardSummary(BaseModel):
    confirmed_revenue_gross: str
    six_doc_completeness_ratio: float
    six_doc_sampled_contracts: int
    six_doc_complete_contracts: int
    pre_contract_unlinked_count: int
    pre_contract_overdue_count: int
    cutoff_red_flag_count: int
    timeline_anomaly_count: int


class WalkthroughQuery(BaseModel):
    contract_id: Optional[int] = None
    project_id: Optional[int] = None
    red_flags_only: bool = False
