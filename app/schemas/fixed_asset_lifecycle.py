# -*- coding: utf-8 -*-
"""固定资产全生命周期 + 样机用途转换 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- 折旧政策 ----------


class FixedAssetPolicyCreate(BaseModel):
    asset_category: str = Field(..., min_length=1, max_length=80)
    useful_life_years: int = Field(..., ge=1, le=100)
    residual_rate: Decimal = Field(default=Decimal("0.0500"), ge=0, le=1)
    depreciation_method: str = Field(default="STRAIGHT_LINE", max_length=32)
    notes: Optional[str] = None


class FixedAssetPolicyUpdate(BaseModel):
    useful_life_years: Optional[int] = Field(None, ge=1, le=100)
    residual_rate: Optional[Decimal] = Field(None, ge=0, le=1)
    depreciation_method: Optional[str] = Field(None, max_length=32)
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class FixedAssetPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    policy_code: str
    asset_category: str
    useful_life_years: int
    residual_rate: Decimal
    depreciation_method: str
    notes: Optional[str] = None
    is_active: bool
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime


# ---------- 资产卡片 ----------


class FixedAssetCreate(BaseModel):
    asset_name: str = Field(..., min_length=1, max_length=200)
    asset_category: str = Field(..., min_length=1, max_length=80)
    company_entity: str = Field(..., min_length=1, max_length=100)
    acceptance_no: Optional[str] = Field(None, max_length=80)
    acceptance_attachment_url: str = Field(
        ..., min_length=1, max_length=500, description="验收附件必传（ZG-085）"
    )
    custodian: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    original_cost: Decimal = Field(..., gt=0)
    acquire_date: date
    useful_life_years: Optional[int] = Field(None, ge=1, le=100)
    residual_rate: Optional[Decimal] = Field(None, ge=0, le=1)
    depreciation_method: Optional[str] = Field(None, max_length=32)
    source_type: str = Field(default="PURCHASE", max_length=40)
    notes: Optional[str] = None
    force_deviation: bool = Field(
        default=False, description="确认偏离集团政策并提交审批"
    )


class FixedAssetUpdate(BaseModel):
    asset_name: Optional[str] = Field(None, max_length=200)
    custodian: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    status: Optional[str] = Field(None, max_length=24)
    idle_since: Optional[date] = None
    impairment_tested_at: Optional[date] = None
    impairment_provision: Optional[Decimal] = Field(None, ge=0)
    notes: Optional[str] = None


class FixedAssetApproveDeviation(BaseModel):
    approved: bool = True
    notes: Optional[str] = None


class FixedAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    asset_code: str
    qr_code: str
    asset_name: str
    asset_category: str
    company_entity: str
    policy_id: Optional[int] = None
    useful_life_years: int
    residual_rate: Decimal
    depreciation_method: str
    policy_deviation: bool
    deviation_approved: bool
    acceptance_no: Optional[str] = None
    acceptance_attachment_url: str
    custodian: Optional[str] = None
    location: Optional[str] = None
    original_cost: Decimal
    accumulated_depreciation: Decimal
    impairment_provision: Decimal
    net_book_value: Decimal
    status: str
    acquire_date: date
    idle_since: Optional[date] = None
    impairment_tested_at: Optional[date] = None
    source_type: Optional[str] = None
    notes: Optional[str] = None
    created_by: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------- 月度折旧 ----------


class DepreciationRunRequest(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$", description="YYYY-MM")


class DepreciationLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    asset_code: str
    amount: Decimal
    opening_nbv: Decimal
    closing_nbv: Decimal


class DepreciationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    run_no: str
    period: str
    status: str
    total_amount: Decimal
    asset_count: int
    journal_draft: Optional[str] = None
    posted_at: Optional[datetime] = None
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    lines: List[DepreciationLineResponse] = []


# ---------- 盘点 ----------


class InventoryCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    inventory_date: date
    company_entity: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None


class InventoryLineCreate(BaseModel):
    asset_id: Optional[int] = None
    asset_code: Optional[str] = Field(None, max_length=40)
    book_status: Optional[str] = Field(None, max_length=24)
    physical_found: bool = True
    physical_location: Optional[str] = Field(None, max_length=200)
    qr_scanned: Optional[str] = Field(None, max_length=80)
    note: Optional[str] = Field(None, max_length=500)


class InventoryLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inventory_id: int
    asset_id: Optional[int] = None
    asset_code: Optional[str] = None
    book_status: Optional[str] = None
    physical_found: bool
    physical_location: Optional[str] = None
    qr_scanned: Optional[str] = None
    diff_type: str
    note: Optional[str] = None


class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    inventory_no: str
    title: str
    inventory_date: date
    company_entity: Optional[str] = None
    status: str
    surplus_count: int
    deficit_count: int
    notes: Optional[str] = None
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    lines: List[InventoryLineResponse] = []


# ---------- 处置 ----------


class DisposalCreate(BaseModel):
    asset_id: int
    disposal_type: str = Field(..., pattern=r"^(SCRAP|SALE)$")
    disposal_date: date
    disposal_proceeds: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: Optional[str] = None


class DisposalDecision(BaseModel):
    approved: bool = True
    notes: Optional[str] = None


class DisposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    disposal_no: str
    asset_id: int
    asset_code: str
    disposal_type: str
    disposal_date: date
    original_cost: Decimal
    accumulated_depreciation: Decimal
    impairment_provision: Decimal
    net_book_value: Decimal
    disposal_proceeds: Decimal
    gain_or_loss: Decimal
    status: str
    journal_draft: Optional[str] = None
    notes: Optional[str] = None
    created_by: Optional[int] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


# ---------- 样机用途转换 ----------


CONVERSION_PATHS = (
    "PROTOTYPE_TO_FIXED_ASSET",
    "PROTOTYPE_TO_LONG_TERM_PREPAID",
    "PROTOTYPE_TO_INVENTORY_SALES",
    "INVENTORY_TO_FIXED_ASSET",
)


class ConversionCreate(BaseModel):
    conversion_path: str = Field(..., description="四类转换路径之一")
    source_ref: str = Field(..., min_length=1, max_length=80)
    source_name: str = Field(..., min_length=1, max_length=200)
    company_entity: str = Field(..., min_length=1, max_length=100)
    before_original_cost: Decimal = Field(..., ge=0)
    before_accumulated: Decimal = Field(default=Decimal("0.00"), ge=0)
    amortization_months: Optional[int] = Field(None, ge=1, le=120)
    sales_revenue: Optional[Decimal] = Field(None, ge=0)
    asset_category: Optional[str] = Field(None, max_length=80)
    acceptance_attachment_url: Optional[str] = Field(None, max_length=500)
    custodian: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=200)
    notes: Optional[str] = None


class ConversionDecision(BaseModel):
    approved: bool = True
    notes: Optional[str] = None


class ConversionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    conversion_no: str
    conversion_path: str
    source_ref: str
    source_name: str
    company_entity: str
    before_original_cost: Decimal
    before_accumulated: Decimal
    before_net_value: Decimal
    after_account: str
    after_book_value: Decimal
    amortization_months: Optional[int] = None
    sales_revenue: Optional[Decimal] = None
    cogs_amount: Optional[Decimal] = None
    target_asset_id: Optional[int] = None
    status: str
    journal_draft: str
    notes: Optional[str] = None
    created_by: Optional[int] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


# ---------- 审计看板 ----------


class AuditFinding(BaseModel):
    finding_type: str
    severity: str
    asset_code: Optional[str] = None
    company_entity: Optional[str] = None
    message: str
    ref_id: Optional[int] = None


class AuditScanResponse(BaseModel):
    scanned_at: datetime
    total_findings: int
    missing_acceptance: List[AuditFinding] = []
    policy_inconsistency: List[AuditFinding] = []
    long_idle_no_impairment: List[AuditFinding] = []
    disposed_still_on_books: List[AuditFinding] = []


class DashboardSummaryResponse(BaseModel):
    asset_total: int = 0
    in_use: int = 0
    idle: int = 0
    pending_scrap: int = 0
    disposed: int = 0
    policy_deviation_pending: int = 0
    conversion_pending: int = 0
    disposal_pending: int = 0
    audit_finding_count: int = 0
