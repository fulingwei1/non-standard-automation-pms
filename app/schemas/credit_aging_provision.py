# -*- coding: utf-8 -*-
"""客户信用与坏账准备请求/响应模式。"""

from datetime import date
from decimal import Decimal
from typing import Dict, Optional

from pydantic import BaseModel, Field


class CreditProfileUpsert(BaseModel):
    customer_id: int
    credit_grade: str = Field(..., description="AAA/AA/A/B/C/BLACKLIST")
    credit_limit: Decimal = Field(..., ge=0)
    account_period_days: int = Field(30, ge=0, le=3650)
    remark: str = ""


class CreditCheckRequest(BaseModel):
    customer_id: int
    proposed_amount: Decimal = Field(..., ge=0)
    override_request_id: Optional[int] = None


class OverrideSubmitRequest(BaseModel):
    customer_id: int
    proposed_amount: Decimal = Field(..., ge=0)
    justification: str = Field(..., min_length=1, max_length=1000)
    business_type: str = "CONTRACT"
    business_ref: str = ""


class OverrideReviewRequest(BaseModel):
    approve: bool
    review_note: str = ""


class ProvisionRateUpdate(BaseModel):
    rates: Dict[str, Decimal]


class IndividualProvisionCreate(BaseModel):
    customer_id: int
    reason: str
    provision_pct: Decimal = Field(Decimal("100"), ge=0, le=100)
    provision_amount: Optional[Decimal] = Field(None, ge=0)
    invoice_id: Optional[int] = None
    note: str = ""


class WorksheetCreateRequest(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    as_of_date: Optional[date] = None
    aging_basis: str = Field("ISSUE_DATE", pattern=r"^(ISSUE_DATE|DUE_DATE)$")
    note: str = ""


class CollectionCreateRequest(BaseModel):
    customer_id: int
    action_type: str
    action_date: date
    content: str = ""
    overdue_amount: Decimal = Field(Decimal("0"), ge=0)
    invoice_id: Optional[int] = None
    channel: str = "LETTER"
    follow_up_date: Optional[date] = None
    result: str = "PENDING"