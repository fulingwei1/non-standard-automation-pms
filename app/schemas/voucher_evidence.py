# -*- coding: utf-8 -*-
"""凭证外部证据勾稽 Schemas。"""

from datetime import date
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class EvidenceCreate(BaseModel):
    evidence_type: str
    external_ref_no: str
    counterparty_name: Optional[str] = None
    amount: float = 0
    evidence_date: date
    period: Optional[str] = None
    project_id: Optional[int] = None
    project_code: Optional[str] = None
    attachment_url: Optional[str] = None
    attachment_no: Optional[str] = None
    remark: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


class EvidenceImportJson(BaseModel):
    records: List[Dict[str, Any]] = Field(default_factory=list)


class EvidenceImportCsv(BaseModel):
    content: str


class ReconcileRequest(BaseModel):
    period: Optional[str] = Field(None, description="YYYY-MM，空则全量")
    amount_tolerance: Optional[float] = Field(None, description="金额容差，默认 0.01")


class ExtractRequest(BaseModel):
    period: Optional[str] = None


class LinkEvidenceRequest(BaseModel):
    evidence_id: int


class ResolveMatchRequest(BaseModel):
    action: str = Field(..., description="SUPPLEMENT/MANUAL_CLEAR/REMEDIATE")
    note: Optional[str] = None
    evidence_id: Optional[int] = None

    model_config = ConfigDict(extra="forbid")
