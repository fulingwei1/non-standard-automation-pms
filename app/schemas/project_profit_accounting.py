# -*- coding: utf-8 -*-
"""项目利润统一口径 schemas。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ProvisionRateUpsert(BaseModel):
    provision_rate: Decimal = Field(..., ge=Decimal("1.5"), le=Decimal("3.0"))
    project_type: Optional[str] = None
    remark: Optional[str] = None


class AllocationCreate(BaseModel):
    project_id: int
    expense_class: str
    amount: Decimal = Field(..., gt=0)
    allocation_method: str = "MANUAL"
    allocation_period: Optional[str] = None
    description: Optional[str] = None


class AccrueProvisionRequest(BaseModel):
    project_id: int
    entry_date: Optional[date] = None
    force: bool = False


class ReverseProvisionRequest(BaseModel):
    project_id: int
    entry_date: Optional[date] = None
    remark: Optional[str] = None


class PostAcceptanceExpenseCreate(BaseModel):
    project_id: int
    expense_type: str
    amount: Decimal = Field(..., gt=0)
    expense_date: date
    expense_category: Optional[str] = "AFTER_SALES"
    tax_amount: Optional[Decimal] = Decimal("0")
    description: Optional[str] = None
    apply_provision_offset: bool = True


class ProjectProfitResponse(BaseModel):
    project_id: int
    project_code: Optional[str] = None
    project_name: Optional[str] = None
    revenue_ex_tax: float
    revenue_basis: str
    tax_rate: float
    final_acceptance_cutoff_date: Optional[str] = None
    cogs_amount: float
    gross_profit: float
    gross_margin_rate: float
    post_acceptance_expense: float
    selling_expense: float
    allocated_period_expense: float
    tax_surcharge: float
    net_profit: float
    net_margin_rate: float
    waterfall: List[Dict[str, Any]] = []

    model_config = ConfigDict(from_attributes=True)


class AllocationSchemeUpdate(BaseModel):
    default_scheme: str
    change_reason: str
    fiscal_year: Optional[int] = None
    remark: Optional[str] = None


class CommonPoolUpsert(BaseModel):
    period: str
    expense_class: str
    amount: Decimal = Field(..., ge=0)
    description: Optional[str] = None
