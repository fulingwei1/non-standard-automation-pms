# -*- coding: utf-8 -*-
"""AI 证据识别 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExtractedFieldsUpdate(BaseModel):
    """人工修正抽取字段。"""

    doc_type: Optional[str] = None
    doc_no: Optional[str] = None
    counterparty_name: Optional[str] = None
    amount: Optional[Decimal] = None
    doc_date: Optional[date] = None
    has_seal_or_signature: Optional[str] = None
    review_note: Optional[str] = None


class LinkConfirmRequest(BaseModel):
    """确认证据挂接。"""

    target_type: str = Field(..., description="PROJECT/CONTRACT/ACCEPTANCE/SHIPMENT/INVOICE/PAYMENT")
    target_id: int
    target_ref: Optional[str] = None
    project_id: Optional[int] = None
    match_score: Optional[Decimal] = None
    match_reasons: Optional[List[str]] = None


class ManualLinkRequest(BaseModel):
    """手动指定挂接目标。"""

    target_type: str
    target_id: int
    target_ref: Optional[str] = None
    project_id: Optional[int] = None


class MatchCandidate(BaseModel):
    target_type: str
    target_id: int
    target_ref: Optional[str] = None
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    counterparty_name: Optional[str] = None
    amount: Optional[Decimal] = None
    doc_date: Optional[date] = None
    match_score: Decimal
    match_reasons: List[str] = Field(default_factory=list)
    link_status: str = "CANDIDATE"


class ConflictItem(BaseModel):
    code: str
    severity: str = "WARNING"
    message: str
    detail: Optional[Dict[str, Any]] = None


class LinkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    document_id: int
    project_id: Optional[int] = None
    target_type: str
    target_id: int
    target_ref: Optional[str] = None
    match_score: Decimal
    match_reasons_json: Optional[str] = None
    link_status: str
    confirmed_by: Optional[int] = None
    confirmed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    document_id: Optional[int] = None
    actor_id: Optional[int] = None
    event_type: str
    field_name: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    message: str
    detail_json: Optional[str] = None
    created_at: Optional[datetime] = None


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    doc_type: str
    status: str
    original_filename: str
    mime_type: Optional[str] = None
    file_size_bytes: int
    file_sha256: str
    storage_path: str
    uploaded_by: Optional[int] = None
    uploaded_at: datetime
    doc_no: Optional[str] = None
    counterparty_name: Optional[str] = None
    amount: Optional[Decimal] = None
    doc_date: Optional[date] = None
    has_seal_or_signature: str
    confidence: Decimal
    extracted_fields_json: Optional[str] = None
    ai_snapshot_json: Optional[str] = None
    extractor_provider: Optional[str] = None
    project_id: Optional[int] = None
    has_conflict: bool
    conflict_codes_json: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    conflicts: List[ConflictItem] = Field(default_factory=list)
    links: List[LinkResponse] = Field(default_factory=list)
    candidates: List[MatchCandidate] = Field(default_factory=list)


class DashboardSummary(BaseModel):
    total_documents: int = 0
    auto_linked_count: int = 0
    pending_review_count: int = 0
    conflict_count: int = 0
    by_doc_type: Dict[str, int] = Field(default_factory=dict)
    by_conflict_code: Dict[str, int] = Field(default_factory=dict)


class UploadTextExtractRequest(BaseModel):
    """无文件、直接传入 OCR/文本结果做端到端抽取（测试与离线场景）。"""

    text: str
    doc_type: Optional[str] = None
    original_filename: str = "manual_text.txt"
    mime_type: str = "text/plain"
