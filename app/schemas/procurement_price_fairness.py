# -*- coding: utf-8 -*-
"""采购比价公允性 Schemas。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PpfConfigUpdate(BaseModel):
    comparison_threshold_amount: Optional[Decimal] = Field(
        None, ge=0, description="强制三方比价金额门槛"
    )
    min_quote_count: Optional[int] = Field(None, ge=1, description="最低有效报价家数")
    deviation_ratio_threshold: Optional[Decimal] = Field(
        None, ge=0, description="历史均价偏离红线比例"
    )
    require_premium_on_non_lowest: Optional[bool] = Field(
        None, description="非最低价中标是否强制溢价说明"
    )


class PpfConfigResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    comparison_threshold_amount: Decimal
    min_quote_count: int
    deviation_ratio_threshold: Decimal
    require_premium_on_non_lowest: bool
    is_active: bool = True
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PpfRfqCreate(BaseModel):
    material_code: str = Field(..., min_length=1)
    material_name: str = Field(..., min_length=1)
    specification: Optional[str] = None
    material_id: Optional[int] = None
    project_id: Optional[int] = None
    quantity: Decimal = Field(Decimal("1"), gt=0)
    estimated_amount: Decimal = Field(Decimal("0"), ge=0)
    remark: Optional[str] = None


class PpfQuoteCreate(BaseModel):
    supplier_name: str = Field(..., min_length=1)
    supplier_id: Optional[int] = None
    unit_price_untaxed: Decimal = Field(..., ge=0)
    unit_price_taxed: Optional[Decimal] = Field(None, ge=0)
    tax_rate: Decimal = Field(Decimal("13"), ge=0)
    delivery_days: Optional[int] = Field(None, ge=0)
    payment_terms: Optional[str] = None
    brand_model: Optional[str] = None
    is_valid: bool = True
    quoted_at: Optional[date] = None
    valid_until: Optional[date] = None
    remark: Optional[str] = None


class PpfSingleSourceSubmit(BaseModel):
    reason: str = Field(..., min_length=1, description="单一来源/指定品牌理由")


class PpfAwardRequest(BaseModel):
    quote_id: int
    premium_reason: Optional[str] = Field(
        None, description="溢价/非最低价中标说明（偏离红线时必填）"
    )


class PpfApprovalDecide(BaseModel):
    approve: bool
    decision_note: Optional[str] = None


class PpfQuoteResponse(BaseModel):
    id: int
    supplier_id: Optional[int] = None
    supplier_name: str
    unit_price_untaxed: Decimal
    unit_price_taxed: Decimal
    tax_rate: Decimal
    delivery_days: Optional[int] = None
    payment_terms: Optional[str] = None
    brand_model: Optional[str] = None
    is_valid: bool = True
    quoted_at: Optional[date] = None
    valid_until: Optional[date] = None

    model_config = ConfigDict(from_attributes=True)


class PpfRfqResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    rfq_no: str
    material_code: str
    material_name: str
    specification: Optional[str] = None
    quantity: Decimal
    estimated_amount: Decimal
    status: str
    is_single_source: bool = False
    single_source_reason: Optional[str] = None
    single_source_approval_status: str = "NONE"
    awarded_quote_id: Optional[int] = None
    premium_reason: Optional[str] = None
    premium_approval_status: str = "NONE"
    award_unit_price: Optional[Decimal] = None
    deviation_ratio: Optional[Decimal] = None
    is_lowest_award: Optional[bool] = None
    quotes: List[PpfQuoteResponse] = []
    valid_quote_count: int = 0
    created_at: Optional[datetime] = None
    awarded_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
