# -*- coding: utf-8 -*-
"""合同用印守卫 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SealAssetCreate(BaseModel):
    seal_code: str = Field(..., max_length=40)
    seal_name: str = Field(..., max_length=100)
    seal_type: str = Field(..., description="COMPANY/CONTRACT/FINANCE/LEGAL_REP")
    custodian_user_id: Optional[int] = None
    location: Optional[str] = None
    remark: Optional[str] = None


class SealAssetUpdate(BaseModel):
    seal_name: Optional[str] = None
    custodian_user_id: Optional[int] = None
    status: Optional[str] = None
    location: Optional[str] = None
    remark: Optional[str] = None
    is_active: Optional[bool] = None


class SealAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    seal_code: str
    seal_name: str
    seal_type: str
    custodian_user_id: Optional[int] = None
    status: str
    location: Optional[str] = None
    remark: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ContractCaseCreate(BaseModel):
    contract_ref: str = Field(..., max_length=80)
    contract_title: str = Field(..., max_length=200)
    amount: Decimal = Field(default=Decimal("0"), ge=0)
    gross_margin_pct: Optional[Decimal] = None
    is_non_standard: bool = False
    version_no: int = Field(default=1, ge=1)
    signed_date: Optional[date] = None
    remark: Optional[str] = None
    assignee_map: Optional[Dict[str, int]] = Field(
        default=None,
        description="节点类型 -> 审批人 user_id",
    )


class CountersignDecision(BaseModel):
    decision: str = Field(..., description="PASS/REJECT/REVISE")
    comment: Optional[str] = None


class CountersignNodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    node_type: str
    sequence: int
    required: bool
    auto_upgraded: bool
    version_no: int
    assignee_user_id: Optional[int] = None
    status: str
    decision: Optional[str] = None
    comment: Optional[str] = None
    decided_at: Optional[datetime] = None


class ContractCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    case_no: str
    contract_ref: str
    contract_title: str
    amount: Decimal
    gross_margin_pct: Optional[Decimal] = None
    is_non_standard: bool
    version_no: int
    status: str
    countersign_required: bool
    countersign_passed_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    signed_date: Optional[date] = None
    backdate_risk: bool
    dual_sign_due_at: Optional[datetime] = None
    dual_sign_overdue: bool
    archive_no: Optional[str] = None
    archive_location: Optional[str] = None
    created_by: int
    remark: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    nodes: List[CountersignNodeOut] = []


class SealApplicationCreate(BaseModel):
    case_id: int
    seal_asset_id: int
    copies: int = Field(default=1, ge=1, le=100)
    purpose: str = Field(..., max_length=500)
    take_out: bool = False
    take_out_destination: Optional[str] = None


class SealApplicationApprove(BaseModel):
    approved: bool = True
    reject_reason: Optional[str] = None


class SealUsageCreate(BaseModel):
    used_at: Optional[datetime] = None
    used_by_user_id: int
    anti_fake_serial: str = Field(..., max_length=64)
    copies_used: int = Field(default=1, ge=1)
    remark: Optional[str] = None


class SealApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    application_no: str
    case_id: int
    seal_asset_id: int
    seal_type: str
    copies: int
    purpose: str
    take_out: bool
    take_out_destination: Optional[str] = None
    status: str
    applicant_user_id: int
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    reject_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SealUsageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    seal_asset_id: int
    used_at: datetime
    used_by_user_id: int
    custodian_user_id: int
    anti_fake_serial: str
    copies_used: int
    remark: Optional[str] = None
    created_at: datetime


class EvidenceSealRequest(BaseModel):
    case_id: int
    file_type: str = Field(..., description="CONTRACT_BODY/DUAL_SIGN_SCAN/ACCEPTANCE")
    file_name: str = Field(..., max_length=255)
    content_base64: Optional[str] = Field(
        default=None, description="文件内容 base64；与 content_text 二选一"
    )
    content_text: Optional[str] = None
    archive_no: Optional[str] = None
    archive_location: Optional[str] = None
    signed_date: Optional[date] = None


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    file_type: str
    file_name: str
    sha256_hex: str
    content_size: int
    sealed_at: datetime
    version_no: int
    uploaded_by: int
    tampered: bool
    remark: Optional[str] = None


class HashVerifyRequest(BaseModel):
    evidence_id: Optional[int] = None
    case_id: Optional[int] = None
    file_type: Optional[str] = None
    content_base64: Optional[str] = None
    content_text: Optional[str] = None
    expected_sha256: Optional[str] = None


class HashVerifyResult(BaseModel):
    matched: bool
    sha256_hex: str
    expected_sha256: Optional[str] = None
    evidence_id: Optional[int] = None
    tampered: bool = False
    backdate_risk: bool = False
    message: str


class CheckRequest(BaseModel):
    """供后续联动调用的门禁检查。"""

    case_id: Optional[int] = None
    contract_ref: Optional[str] = None
    action: str = Field(
        ...,
        description="START_SEAL_APPLICATION / REGISTER_SEAL / MARK_EFFECTIVE / VERIFY_HASH",
    )
    amount: Optional[Decimal] = None
    gross_margin_pct: Optional[Decimal] = None
    is_non_standard: Optional[bool] = None


class CheckResult(BaseModel):
    allowed: bool
    reason: str
    case_id: Optional[int] = None
    status: Optional[str] = None
    missing_nodes: List[str] = []
    backdate_risk: bool = False
    dual_sign_overdue: bool = False
    details: Dict[str, Any] = {}


class ArchiveUpdate(BaseModel):
    archive_no: Optional[str] = None
    archive_location: Optional[str] = None
    signed_date: Optional[date] = None


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: Optional[int] = None
    event_type: str
    actor_user_id: Optional[int] = None
    severity: str
    summary: str
    detail_json: Optional[str] = None
    created_at: datetime


class WorkbenchOut(BaseModel):
    pending_countersign: List[ContractCaseOut] = []
    seal_applications: List[SealApplicationOut] = []
    overdue_dual_sign: List[ContractCaseOut] = []
    backdate_risks: List[ContractCaseOut] = []
    seal_assets: List[SealAssetOut] = []
