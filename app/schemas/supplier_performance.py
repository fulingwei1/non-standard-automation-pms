# -*- coding: utf-8 -*-
"""供应商交期质量绩效与 IPO 核查 Schemas。"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SupplierPerfProfileUpsert(BaseModel):
    admission_status: Optional[str] = Field(None, description="PENDING/APPROVED/REJECTED")
    cooperation_status: Optional[str] = Field(
        None, description="ACTIVE/FROZEN/BLACKLISTED"
    )
    is_related_party: Optional[bool] = None
    related_party_type: Optional[str] = None
    related_party_note: Optional[str] = None
    business_license_expiry: Optional[date] = None
    iso_cert_expiry: Optional[date] = None
    industry_cert_expiry: Optional[date] = None
    qualification_remark: Optional[str] = None
    last_annual_review_date: Optional[date] = None
    next_annual_review_date: Optional[date] = None
    remark: Optional[str] = None


class SupplierPerfProfileResponse(BaseModel):
    id: Optional[int] = None
    tenant_id: int
    vendor_id: int
    vendor_code: Optional[str] = None
    vendor_name: Optional[str] = None
    admission_status: str = "PENDING"
    cooperation_status: str = "ACTIVE"
    is_related_party: bool = False
    related_party_type: Optional[str] = None
    related_party_note: Optional[str] = None
    business_license_expiry: Optional[date] = None
    iso_cert_expiry: Optional[date] = None
    industry_cert_expiry: Optional[date] = None
    qualification_remark: Optional[str] = None
    last_annual_review_date: Optional[date] = None
    next_annual_review_date: Optional[date] = None
    license_status: Optional[str] = None
    iso_status: Optional[str] = None
    industry_cert_status: Optional[str] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SupplierPerfWeightUpdate(BaseModel):
    otd_weight: Optional[float] = Field(None, ge=0, le=100)
    iqc_weight: Optional[float] = Field(None, ge=0, le=100)
    price_weight: Optional[float] = Field(None, ge=0, le=100)
    response_weight: Optional[float] = Field(None, ge=0, le=100)
    grade_a_min: Optional[float] = Field(None, ge=0, le=100)
    grade_b_min: Optional[float] = Field(None, ge=0, le=100)
    grade_c_min: Optional[float] = Field(None, ge=0, le=100)
    single_vendor_redline_pct: Optional[float] = Field(None, ge=0, le=100)
    top5_redline_pct: Optional[float] = Field(None, ge=0, le=100)
    cert_warn_days: Optional[int] = Field(None, ge=1, le=365)
    price_anomaly_ratio: Optional[float] = Field(None, ge=1.0, le=10)
    remark: Optional[str] = None


class SupplierPerfWeightResponse(BaseModel):
    id: Optional[int] = None
    tenant_id: int
    otd_weight: float
    iqc_weight: float
    price_weight: float
    response_weight: float
    grade_a_min: float
    grade_b_min: float
    grade_c_min: float
    single_vendor_redline_pct: float
    top5_redline_pct: float
    cert_warn_days: int
    price_anomaly_ratio: float
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class EvaluateRequest(BaseModel):
    period_type: str = Field("MONTH", description="MONTH/YEAR")
    period_key: str = Field(..., description="YYYY-MM 或 YYYY")
    vendor_ids: Optional[List[int]] = None


class StatusActionRequest(BaseModel):
    note: Optional[str] = None


class PeriodScoreResponse(BaseModel):
    id: Optional[int] = None
    vendor_id: int
    vendor_code: Optional[str] = None
    vendor_name: Optional[str] = None
    period_type: str
    period_key: str
    otd_rate: float
    avg_delay_days: float
    iqc_pass_rate: float
    claim_count: int = 0
    rework_count: int = 0
    price_score: float
    response_score: float
    overall_score: float
    grade: str
    rank_no: Optional[int] = None
    total_orders: int = 0
    is_related_party: bool = False
    cooperation_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LeaderboardResponse(BaseModel):
    period_type: str
    period_key: str
    red_list: List[Dict[str, Any]] = []
    black_list: List[Dict[str, Any]] = []
    all: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {}
