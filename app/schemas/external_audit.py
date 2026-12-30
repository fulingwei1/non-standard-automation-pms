# -*- coding: utf-8 -*-
"""外部审计授权 Schema。"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExternalAuditGrantCreate(BaseModel):
    org_name: str = Field(..., min_length=1, max_length=200)
    intermediary_type: str = Field(..., description="BROKER/CPA/LAWYER/OTHER")
    visitor_name: str = Field(..., min_length=1, max_length=100)
    visitor_email: str = Field(..., min_length=3, max_length=200)
    scopes: List[str] = Field(..., min_length=1)
    effective_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    days_valid: int = Field(default=30, ge=1, le=365)
    mask_level: str = Field(default="STANDARD")
    watermark_template: Optional[str] = None
    remark: Optional[str] = None


class ExternalAuditGrantExtend(BaseModel):
    expires_at: Optional[datetime] = None
    extra_days: Optional[int] = Field(default=None, ge=1, le=365)


class ExternalAuditGrantUpdate(BaseModel):
    scopes: Optional[List[str]] = None
    mask_level: Optional[str] = None
    watermark_template: Optional[str] = None


class ExternalAuditGrantRevoke(BaseModel):
    reason: Optional[str] = None


class ExternalAuditGrantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    grant_no: str
    org_name: str
    intermediary_type: str
    visitor_name: str
    visitor_email: str
    scopes_json: str
    effective_at: datetime
    expires_at: datetime
    mask_level: str
    watermark_template: Optional[str] = None
    status: str
    token_prefix: Optional[str] = None
    issued_by: Optional[int] = None
    revoked_at: Optional[datetime] = None
    revoked_by: Optional[int] = None
    revoke_reason: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ExternalAuditGrantIssueResponse(BaseModel):
    grant: ExternalAuditGrantResponse
    raw_token: str = Field(..., description="明文令牌，仅此一次返回，请妥善保存")


class ExternalAuditDashboard(BaseModel):
    active_grants: int
    access_last_7d: int
    exports_last_7d: int
    blocked_last_7d: int
    expiring_within_7d: int


class ExternalAuditAccessLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    grant_id: Optional[int] = None
    grant_no: Optional[str] = None
    org_name: Optional[str] = None
    visitor_name: Optional[str] = None
    action: str
    target_module: Optional[str] = None
    target_path: Optional[str] = None
    http_method: Optional[str] = None
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    mask_level: Optional[str] = None
    blocked: bool
    block_reason: Optional[str] = None
    created_at: datetime


class PortalSummaryResponse(BaseModel):
    grant_no: str
    org_name: str
    visitor_name: str
    intermediary_type: str
    mask_level: str
    scopes: List[str]
    scope_labels: Dict[str, str]
    effective_at: Optional[str] = None
    expires_at: Optional[str] = None
    watermark: str


class ScopeSummaryResponse(BaseModel):
    scope: str
    scope_label: str
    mask_level: str
    watermark: str
    items: List[Dict[str, Any]]
    total: int
