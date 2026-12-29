# -*- coding: utf-8 -*-
"""质检隔离 / MRB / 索赔联动请求模型。"""

from typing import List, Optional

from pydantic import BaseModel, Field


class SyncFailInspectionRequest(BaseModel):
    inspection_id: int = Field(..., description="质检记录ID")
    project_id: Optional[int] = None
    purchase_order_id: Optional[int] = None
    vendor_id: Optional[int] = None
    evidence_links: Optional[List[str]] = None
    request_id: Optional[str] = Field(None, max_length=64)


class MrbDecisionRequest(BaseModel):
    ncr_id: int
    disposition: str = Field(..., description="RETURN_REPLACE/REWORK/CONCESSION/SCRAP")
    quality_vote: Optional[str] = None
    engineering_vote: Optional[str] = None
    purchasing_vote: Optional[str] = None
    production_vote: Optional[str] = None
    risk_assessment: Optional[str] = None
    approver_id: Optional[int] = None
    approver_sign: Optional[str] = None
    remark: Optional[str] = None
    rework_hours: float = 0
    material_cost: float = 0
    labor_rate: float = 0
    scrap_amount: float = 0
    request_id: Optional[str] = Field(None, max_length=64)


class SupplierClaimRequest(BaseModel):
    ncr_id: int
    claim_type: str = Field(..., description="RETURN/REWORK_FEE/EXPRESS_FREIGHT/SCRAP_LOSS")
    amount: float
    evidence_links: Optional[List[str]] = None
    remark: Optional[str] = None
    request_id: Optional[str] = Field(None, max_length=64)


class ClaimConfirmRequest(BaseModel):
    status: str


class ClaimSettlementRequest(BaseModel):
    deducted: bool = True
