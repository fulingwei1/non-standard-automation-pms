# -*- coding: utf-8 -*-
"""供应商准入 / AVL Pydantic 模式。"""

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class QualificationDocIn(BaseModel):
    doc_type: str = Field(..., description="资质类型")
    doc_name: Optional[str] = None
    file_url: Optional[str] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    is_required: bool = True
    remark: Optional[str] = None


class QualificationDocOut(QualificationDocIn):
    id: int
    application_id: int
    model_config = ConfigDict(from_attributes=True)


class ApplicationCreate(BaseModel):
    company_name: str
    uscc: str = Field(..., min_length=8, max_length=32)
    bank_name: Optional[str] = None
    bank_account: Optional[str] = None
    main_category: str
    related_party_declared: bool = False
    related_party_note: Optional[str] = None
    vendor_id: Optional[int] = None
    qualifications: List[QualificationDocIn] = Field(default_factory=list)


class ApplicationOut(BaseModel):
    id: int
    tenant_id: int
    application_no: str
    vendor_id: Optional[int] = None
    company_name: str
    uscc: str
    bank_name: Optional[str] = None
    bank_account: Optional[str] = None
    main_category: str
    related_party_declared: bool
    related_party_note: Optional[str] = None
    status: str
    reject_reason: Optional[str] = None
    submitted_at: Optional[datetime] = None
    qualifications: List[QualificationDocOut] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class SampleReviewCreate(BaseModel):
    application_id: int
    sample_batch_no: str
    rectification_items: Optional[str] = None


class PartyOpinionIn(BaseModel):
    party: str = Field(..., description="quality/engineering/procurement")
    result: str = Field(..., description="PASS/CONDITIONAL_PASS/REJECT")
    comment: Optional[str] = None
    rectification_items: Optional[str] = None


class SampleReviewOut(BaseModel):
    id: int
    tenant_id: int
    application_id: int
    sample_batch_no: str
    quality_result: Optional[str] = None
    quality_comment: Optional[str] = None
    engineering_result: Optional[str] = None
    engineering_comment: Optional[str] = None
    procurement_result: Optional[str] = None
    procurement_comment: Optional[str] = None
    rectification_items: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class AvlApproveIn(BaseModel):
    application_id: int
    sample_review_id: int
    vendor_id: Optional[int] = None
    status: str = "APPROVED"
    effective_days: int = 365


class AvlStatusUpdateIn(BaseModel):
    status: str
    reason: Optional[str] = None


class AvlEntryOut(BaseModel):
    id: int
    tenant_id: int
    vendor_id: int
    application_id: Optional[int] = None
    sample_review_id: Optional[int] = None
    avl_no: str
    status: str
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None
    next_review_date: Optional[date] = None
    status_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class PoGuardCheckIn(BaseModel):
    vendor_id: int


class PoGuardCheckOut(BaseModel):
    allowed: bool
    error_code: Optional[str] = None
    message: str
    avl_no: Optional[str] = None
    avl_status: Optional[str] = None
