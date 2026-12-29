# -*- coding: utf-8 -*-
"""设备校准与折旧分摊 API Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AssetCreate(BaseModel):
    asset_no: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(default="INSTRUMENT")
    ownership_type: str
    original_value: Decimal
    residual_rate: Decimal = Decimal("0")
    depreciation_years: int
    calibration_cycle_days: int = 365
    last_calibration_date: Optional[date] = None
    calibration_valid_until: Optional[date] = None
    remark: Optional[str] = None


class AssetUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    ownership_type: Optional[str] = None
    original_value: Optional[Decimal] = None
    residual_rate: Optional[Decimal] = None
    depreciation_years: Optional[int] = None
    calibration_cycle_days: Optional[int] = None
    remark: Optional[str] = None


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_no: str
    name: str
    category: str
    ownership_type: str
    original_value: Decimal
    residual_rate: Decimal
    depreciation_years: int
    calibration_cycle_days: int
    last_calibration_date: Optional[date] = None
    calibration_valid_until: Optional[date] = None
    status: str
    is_locked: bool
    remark: Optional[str] = None


class CertificateUpload(BaseModel):
    certificate_no: str = Field(..., min_length=1, max_length=100)
    calibrated_at: date
    valid_until: Optional[date] = None
    file_url: Optional[str] = None
    note: Optional[str] = None


class PreUseCheckRequest(BaseModel):
    purpose: str = Field(default="inspection", max_length=100)


class PreUseCheckResult(BaseModel):
    allowed: bool
    asset_id: int
    asset_no: str
    status: str
    is_locked: bool
    message: str


class MachineHourCreate(BaseModel):
    asset_id: int
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    target_type: str
    target_id: Optional[int] = None
    target_code: str = Field(..., min_length=1, max_length=64)
    target_name: Optional[str] = None
    hours: Decimal
    note: Optional[str] = None


class MachineHourOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    period: str
    target_type: str
    target_id: Optional[int] = None
    target_code: str
    target_name: Optional[str] = None
    hours: Decimal
    note: Optional[str] = None


class AllocationGenerateRequest(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    asset_ids: Optional[List[int]] = None


class AllocationLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_type: str
    target_id: Optional[int] = None
    target_code: str
    target_name: Optional[str] = None
    hours: Decimal
    amount: Decimal
    expense_type: str


class AllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    period: str
    monthly_depreciation: Decimal
    rd_amount: Decimal
    production_amount: Decimal
    rd_hours: Decimal
    production_hours: Decimal
    total_hours: Decimal
    lines: List[AllocationLineOut] = []


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    actor_id: Optional[int] = None
    action: str
    detail: Optional[str] = None
    created_at: datetime
