# -*- coding: utf-8 -*-
"""关联方及关联交易管控 Schema（ZG-123~129、ZG-157）"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------- Related Party ----------


class RelatedPartyCreate(BaseModel):
    party_name: str = Field(..., max_length=200, description="关联方名称")
    unified_social_credit_code: Optional[str] = Field(None, max_length=32)
    relation_type: str = Field(
        ...,
        description="控股股东/实控人/董监高及近亲属/控制或参股企业/母子公司/其他",
    )
    recognition_date: date
    status: str = Field(default="ACTIVE")
    penetration_note: Optional[str] = None
    mapped_customer_id: Optional[int] = None
    mapped_supplier_id: Optional[int] = None
    is_controlling_shareholder: bool = False
    remark: Optional[str] = None


class RelatedPartyUpdate(BaseModel):
    party_name: Optional[str] = Field(None, max_length=200)
    unified_social_credit_code: Optional[str] = Field(None, max_length=32)
    relation_type: Optional[str] = None
    recognition_date: Optional[date] = None
    status: Optional[str] = None
    penetration_note: Optional[str] = None
    mapped_customer_id: Optional[int] = None
    mapped_supplier_id: Optional[int] = None
    is_controlling_shareholder: Optional[bool] = None
    remark: Optional[str] = None


class RelatedPartyResponse(BaseModel):
    id: int
    tenant_id: int
    party_name: str
    unified_social_credit_code: Optional[str] = None
    relation_type: str
    recognition_date: date
    status: str
    penetration_note: Optional[str] = None
    mapped_customer_id: Optional[int] = None
    mapped_supplier_id: Optional[int] = None
    is_controlling_shareholder: bool = False
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RelatedPartyReviewCreate(BaseModel):
    related_party_id: int
    review_year: int
    review_period: str = Field(..., description="ANNUAL/Q1/Q2/Q3/Q4")
    review_date: date
    review_result: str = Field(..., description="CONFIRMED/ADJUSTED/REMOVED")
    findings: Optional[str] = None


class RelatedPartyReviewResponse(BaseModel):
    id: int
    tenant_id: int
    related_party_id: int
    review_year: int
    review_period: str
    reviewer_id: Optional[int] = None
    review_date: date
    review_result: str
    findings: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ---------- Transactions ----------


class RelatedPartyTransactionCreate(BaseModel):
    related_party_id: int
    transaction_type: str
    contract_no: Optional[str] = None
    amount_tax_incl: Decimal
    amount_tax_excl: Decimal
    pricing_basis: str
    comparable_avg_price: Optional[Decimal] = None
    transaction_date: date
    remark: Optional[str] = None


class RelatedPartyTransactionApprove(BaseModel):
    approval_passed: bool = True
    recused_approvers: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="回避表决记录，如 [{user_id, reason}]"
    )
    note: Optional[str] = None


class RelatedPartyTransactionResponse(BaseModel):
    id: int
    tenant_id: int
    related_party_id: int
    transaction_type: str
    contract_no: Optional[str] = None
    amount_tax_incl: Decimal
    amount_tax_excl: Decimal
    pricing_basis: str
    comparable_avg_price: Optional[Decimal] = None
    price_variance_pct: Optional[Decimal] = None
    transaction_date: date
    status: str
    approval_level: str
    requires_graded_approval: bool
    recused_approvers: Optional[str] = None
    approval_passed: bool
    settled: bool
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ---------- Intercompany Fund ----------


class IntercompanyFundLedgerCreate(BaseModel):
    from_entity: str
    to_entity: str
    business_nature: str
    amount: Decimal
    settled_amount: Decimal = Decimal("0")
    start_date: date
    end_date: Optional[date] = None
    interest_rate_note: Optional[str] = None
    contract_attachment: Optional[str] = None
    related_party_id: Optional[int] = None
    is_non_operating: bool = False
    remark: Optional[str] = None


class IntercompanyFundSettle(BaseModel):
    settle_amount: Decimal = Field(..., description="本次清偿金额")
    note: Optional[str] = None


class IntercompanyFundLedgerResponse(BaseModel):
    id: int
    tenant_id: int
    from_entity: str
    to_entity: str
    business_nature: str
    amount: Decimal
    settled_amount: Decimal
    balance: Decimal
    start_date: date
    end_date: Optional[date] = None
    interest_rate_note: Optional[str] = None
    contract_attachment: Optional[str] = None
    related_party_id: Optional[int] = None
    is_non_operating: bool
    status: str
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class FundOccupationAlertResponse(BaseModel):
    id: int
    tenant_id: int
    ledger_id: Optional[int] = None
    related_party_id: Optional[int] = None
    alert_level: str
    alert_type: str
    message: str
    blocked: bool
    acknowledged: bool
    actor_id: Optional[int] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RelatedPartyControlConfigUpdate(BaseModel):
    price_variance_threshold_pct: Optional[Decimal] = None
    material_amount_threshold: Optional[Decimal] = None
    board_amount_threshold: Optional[Decimal] = None
    shareholders_amount_threshold: Optional[Decimal] = None


class RelatedPartyControlConfigResponse(BaseModel):
    id: int
    tenant_id: int
    price_variance_threshold_pct: Decimal
    material_amount_threshold: Decimal
    board_amount_threshold: Decimal
    shareholders_amount_threshold: Decimal

    class Config:
        from_attributes = True


class DisclosureSummaryItem(BaseModel):
    key: str
    transaction_type: Optional[str] = None
    related_party_name: Optional[str] = None
    total_amount: Decimal
    ratio_pct: Optional[Decimal] = None
    count: int
