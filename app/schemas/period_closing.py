# -*- coding: utf-8 -*-
"""月度财务关账 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AccountingPeriodCreate(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$", description="会计期间 YYYY-MM")


class AccountingPeriodResponse(BaseModel):
    id: int
    tenant_id: int
    period: str
    status: str
    start_date: date
    end_date: date
    closed_at: Optional[datetime] = None
    closed_by: Optional[int] = None
    reopen_reason: Optional[str] = None
    reopen_approver_id: Optional[int] = None
    reopen_approved_at: Optional[datetime] = None
    force_close_note: Optional[str] = None
    revision: int

    model_config = ConfigDict(from_attributes=True)


class ChecklistItemResponse(BaseModel):
    id: int
    period_id: int
    category: str
    title: str
    severity: str
    status: str
    ref_type: Optional[str] = None
    ref_id: Optional[int] = None
    ref_no: Optional[str] = None
    detail: Optional[str] = None
    count: int

    model_config = ConfigDict(from_attributes=True)


class ChecklistReportResponse(BaseModel):
    period: str
    period_id: int
    blocker_count: int
    warning_count: int
    items: List[ChecklistItemResponse]
    can_close: bool


class ClosePeriodRequest(BaseModel):
    force: bool = Field(False, description="存在阻断项时是否强制关账")
    force_note: Optional[str] = Field(None, max_length=600, description="强制关账审批意见")
    request_id: Optional[str] = Field(None, max_length=36, description="幂等请求ID")


class ReopenPeriodRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=600, description="反关账原因")
    approver_id: int = Field(..., description="审批人用户ID")
    request_id: Optional[str] = Field(None, max_length=36, description="幂等请求ID")


class GuardCheckRequest(BaseModel):
    business_date: date = Field(..., description="业务日期")
    action: str = Field("write", description="操作类型 write/update/delete/backdate")


class GuardCheckResponse(BaseModel):
    allowed: bool
    period: Optional[str] = None
    status: Optional[str] = None
    message: str = ""


class VoucherLineResponse(BaseModel):
    line_no: int
    account_code: str
    account_name: str
    summary: str
    debit: Decimal
    credit: Decimal
    project_code: Optional[str] = None
    customer_name: Optional[str] = None
    supplier_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class VoucherResponse(BaseModel):
    id: int
    voucher_no: str
    voucher_date: date
    source_type: str
    summary: str
    total_debit: Decimal
    total_credit: Decimal
    is_balanced: bool
    is_adjustment: bool
    lines: List[VoucherLineResponse] = []

    model_config = ConfigDict(from_attributes=True)


class VoucherPreviewResponse(BaseModel):
    period: str
    period_id: int
    vouchers: List[VoucherResponse]
    balanced: bool
    total_debit: Decimal
    total_credit: Decimal


class AdjustmentCreateRequest(BaseModel):
    closed_period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    open_period: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    reason: str = Field(..., min_length=1, max_length=600)
    adjustment_type: str = Field("RED_REVERSAL", max_length=32)
    lines: List[VoucherLineResponse] = Field(default_factory=list)


class AuditLogResponse(BaseModel):
    id: int
    period_id: int
    actor_id: int
    action: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    reason: str
    request_id: str
    approver_id: Optional[int] = None
    approved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PeriodListResponse(BaseModel):
    items: List[AccountingPeriodResponse]
    total: int
