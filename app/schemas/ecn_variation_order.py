# -*- coding: utf-8 -*-
"""ECN Variation Order (VO) schemas."""

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class VariationOrderCreate(BaseModel):
    assessment_id: Optional[int] = None
    responsibility: Optional[str] = Field(
        default=None,
        description="CUSTOMER_REQUEST/DESIGN_ERROR/SUPPLIER_CHANGE/SITE_CONDITION",
    )
    customer_contact: Optional[str] = None
    remark: Optional[str] = None


class VariationOrderTransition(BaseModel):
    status: str = Field(
        ...,
        description=(
            "DRAFT/INTERNAL_REVIEW/PENDING_CUSTOMER/"
            "CUSTOMER_SIGNED/CUSTOMER_REJECTED_ABSORBED"
        ),
    )
    remark: Optional[str] = None
    rejection_reason: Optional[str] = None
    customer_contact: Optional[str] = None
    signed_date: Optional[date] = None


class VariationOrderResponse(BaseModel):
    id: int
    ecn_id: int
    vo_no: str
    status: str
    responsibility: Optional[str] = None
    suggested_vo_amount: Optional[Decimal] = None
    schedule_delay_days: Optional[int] = 0
    contract_delay_warning: Optional[bool] = False
