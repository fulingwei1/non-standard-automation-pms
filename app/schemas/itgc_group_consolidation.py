# -*- coding: utf-8 -*-
"""ITGC / 集团合并抵消 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ItgcChangeRequestCreate(BaseModel):
    change_no: str = Field(..., max_length=32)
    title: str = Field(..., max_length=200)
    requester_id: int
    developer_id: int
    tester_id: Optional[int] = None
    rollback_plan: Optional[str] = None
    remark: Optional[str] = None


class ItgcChangeDeployRequest(BaseModel):
    deployer_id: int = Field(..., description="上线审批人/发布人")
    test_evidence_path: str = Field(..., min_length=1, max_length=500)
    test_evidence_summary: Optional[str] = Field(None, max_length=600)
    deployed_at: Optional[datetime] = None


class ItgcChangeRequestResponse(BaseModel):
    id: int
    tenant_id: int
    change_no: str
    title: str
    requester_id: int
    developer_id: int
    tester_id: Optional[int] = None
    deployer_id: Optional[int] = None
    status: str
    requested_at: Optional[datetime] = None
    deployed_at: Optional[datetime] = None
    rollback_plan: Optional[str] = None
    test_evidence_path: Optional[str] = None
    test_evidence_summary: Optional[str] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ItgcBackupDrillCreate(BaseModel):
    backup_object: str = Field(..., max_length=120)
    backup_cycle: str = Field("DAILY", max_length=32)
    last_backup_status: str = Field("UNKNOWN", max_length=24)
    last_backup_at: Optional[datetime] = None
    last_drill_at: Optional[date] = None
    next_drill_due: Optional[date] = None
    rto_hours: Optional[Decimal] = None
    rpo_hours: Optional[Decimal] = None
    evidence_path: Optional[str] = None
    signer_id: Optional[int] = None
    remark: Optional[str] = None


class ItgcBackupDrillResponse(BaseModel):
    id: int
    tenant_id: int
    backup_object: str
    backup_cycle: str
    last_backup_status: str
    last_backup_at: Optional[datetime] = None
    last_drill_at: Optional[date] = None
    next_drill_due: Optional[date] = None
    rto_hours: Optional[Decimal] = None
    rpo_hours: Optional[Decimal] = None
    evidence_path: Optional[str] = None
    signer_id: Optional[int] = None
    alert_status: str
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ItgcPrivilegedOpCreate(BaseModel):
    ticket_no: str = Field(..., max_length=32)
    target_system: str = Field(..., max_length=120)
    operation_summary: str = Field(..., max_length=600)
    requester_id: int
    before_snapshot: Optional[str] = None


class ItgcPrivilegedOpApproveRequest(BaseModel):
    approver_id: int
    after_snapshot: Optional[str] = None


class ItgcPrivilegedOpReviewRequest(BaseModel):
    reviewer_id: int


class ItgcPrivilegedOpResponse(BaseModel):
    id: int
    tenant_id: int
    ticket_no: str
    target_system: str
    operation_summary: str
    requester_id: int
    approver_id: Optional[int] = None
    reviewer_id: Optional[int] = None
    status: str
    before_snapshot: Optional[str] = None
    after_snapshot: Optional[str] = None
    approved_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ItgcControlAssessmentUpsert(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-Q[1-4]$|^\d{4}-\d{2}$")
    control_code: str = Field(..., pattern=r"^IT-(0[1-9]|1[0-5])$")
    effectiveness: str = Field(..., max_length=24)
    defect_no: Optional[str] = None
    remediation_status: str = Field("N_A", max_length=24)
    evidence_path: Optional[str] = None
    remark: Optional[str] = None


class ItgcControlAssessmentResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    control_code: str
    control_name: str
    effectiveness: str
    defect_no: Optional[str] = None
    remediation_status: str
    assessed_by: Optional[int] = None
    assessed_at: Optional[datetime] = None
    evidence_path: Optional[str] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class InventoryGlReconciliationCreate(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    entity_code: str = Field(..., max_length=32)
    entity_name: str = Field(..., max_length=120)
    pms_balance: Decimal = Field(Decimal("0"))
    gl_1403: Decimal = Field(Decimal("0"))
    gl_1405: Decimal = Field(Decimal("0"))
    gl_1406: Decimal = Field(Decimal("0"))
    diff_provisional: Decimal = Field(Decimal("0"))
    diff_in_transit: Decimal = Field(Decimal("0"))
    diff_goods_issued: Decimal = Field(Decimal("0"))
    diff_stocktake_loss: Decimal = Field(Decimal("0"))
    diff_other: Decimal = Field(Decimal("0"))
    remark: Optional[str] = None


class InventoryGlReconciliationResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    entity_code: str
    entity_name: str
    pms_balance: Decimal
    gl_1403: Decimal
    gl_1405: Decimal
    gl_1406: Decimal
    gl_total: Decimal
    difference_amount: Decimal
    diff_provisional: Decimal
    diff_in_transit: Decimal
    diff_goods_issued: Decimal
    diff_stocktake_loss: Decimal
    diff_other: Decimal
    status: str
    prepared_by: Optional[int] = None
    reviewed_by: Optional[int] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FxBankReconciliationCreate(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    entity_code: str = Field(..., max_length=32)
    entity_name: str = Field(..., max_length=120)
    currency: str = Field(..., pattern=r"^(HKD|USD|EUR)$")
    bank_account: str = Field(..., max_length=64)
    book_fx_balance: Decimal = Field(Decimal("0"))
    closing_rate: Decimal = Field(Decimal("0"))
    book_cny: Decimal = Field(Decimal("0"))
    bank_confirm_balance: Decimal = Field(Decimal("0"))
    remark: Optional[str] = None


class FxBankReconciliationResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    entity_code: str
    entity_name: str
    currency: str
    bank_account: str
    book_fx_balance: Decimal
    closing_rate: Decimal
    expected_cny: Decimal
    book_cny: Decimal
    fx_gain_loss_adj: Decimal
    bank_confirm_balance: Decimal
    bank_diff: Decimal
    adjust_status: str
    prepared_by: Optional[int] = None
    reviewed_by: Optional[int] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class EliminationLine(BaseModel):
    account_code: str
    account_name: str = ""
    debit: Decimal = Field(Decimal("0"))
    credit: Decimal = Field(Decimal("0"))
    entity_code: Optional[str] = None
    memo: Optional[str] = None


class GroupConsolidationEliminationCreate(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    elim_no: str = Field(..., max_length=32)
    elim_type: str = Field(..., max_length=48)
    description: str = Field("", max_length=400)
    lines: List[EliminationLine] = Field(default_factory=list)


class GroupConsolidationEliminationResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    elim_no: str
    elim_type: str
    description: str
    debit_amount: Decimal
    credit_amount: Decimal
    is_balanced: bool
    status: str
    lines_json: Optional[str] = None
    prepared_by: Optional[int] = None
    posted_by: Optional[int] = None
    posted_at: Optional[datetime] = None
    locked_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class FinancialReportChecklistSignRequest(BaseModel):
    role: str = Field(..., pattern=r"^(preparer|finance_manager|cfo)$")
    signer_id: int
    evidence_path: Optional[str] = None
    remark: Optional[str] = None


class FinancialReportChecklistResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    item_code: str
    item_name: str
    status: str
    preparer_id: Optional[int] = None
    preparer_signed_at: Optional[datetime] = None
    finance_manager_id: Optional[int] = None
    manager_signed_at: Optional[datetime] = None
    cfo_id: Optional[int] = None
    cfo_signed_at: Optional[datetime] = None
    evidence_path: Optional[str] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AuditPackExportResponse(BaseModel):
    format: str
    generated_at: str
    sections: Dict[str, Any]
