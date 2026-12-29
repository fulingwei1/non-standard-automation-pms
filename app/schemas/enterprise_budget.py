# -*- coding: utf-8 -*-
"""全面预算 Pydantic 模式。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class BudgetLineInput(BaseModel):
    account_pool: str
    period_type: str
    period_key: str
    budget_amount: Decimal = Field(default=Decimal("0.00"))
    remark: Optional[str] = None


class PlanCreate(BaseModel):
    fiscal_year: int
    scope_level: str
    title: str
    lines: List[BudgetLineInput]
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    remark: Optional[str] = None


class PlanLinesUpdate(BaseModel):
    lines: List[BudgetLineInput]


class PlanApproveRequest(BaseModel):
    note: Optional[str] = None
    approved: bool = True


class LineResponse(BaseModel):
    id: int
    account_pool: str
    period_type: str
    period_key: str
    budget_amount: Decimal
    reserved_amount: Decimal
    actual_amount: Decimal
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PlanResponse(BaseModel):
    id: int
    plan_no: str
    fiscal_year: int
    scope_level: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    version_label: str
    version_no: int
    status: str
    title: str
    remark: Optional[str] = None
    created_by: int
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    lines: List[LineResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ThresholdUpdate(BaseModel):
    yellow_pct: Optional[Decimal] = None
    red_pct: Optional[Decimal] = None
    hard_block: Optional[bool] = None


class ThresholdResponse(BaseModel):
    id: int
    tenant_id: int
    yellow_pct: Decimal
    red_pct: Decimal
    hard_block: bool
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class ReserveRequest(BaseModel):
    line_id: int
    amount: Decimal
    ref_type: str
    ref_id: str
    remark: Optional[str] = None


class AvailabilityCheckRequest(BaseModel):
    line_id: int
    amount: Decimal


class AdjustmentCreate(BaseModel):
    adjustment_type: str
    fiscal_year: int
    to_line_id: int
    amount: Decimal
    reason: str
    from_line_id: Optional[int] = None


class AdjustmentApproveRequest(BaseModel):
    note: Optional[str] = None
    approved: bool = True


class AdjustmentResponse(BaseModel):
    id: int
    adjustment_no: str
    adjustment_type: str
    fiscal_year: int
    from_line_id: Optional[int] = None
    to_line_id: int
    amount: Decimal
    status: str
    reason: str
    created_by: int
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    approval_note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class VersionCreateRequest(BaseModel):
    title: Optional[str] = None
