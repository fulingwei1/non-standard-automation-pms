# -*- coding: utf-8 -*-
"""销售费用合规审查 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SalesExpenseClaimCreate(BaseModel):
    """创建费用单。"""

    expense_type: str = Field(description="费用类型")
    expense_date: date
    amount: Decimal = Field(description="金额")
    attendee_count: Optional[int] = Field(None, ge=1, description="招待人数")
    project_id: Optional[int] = None
    customer_id: Optional[int] = None
    invoice_no: Optional[str] = Field(None, max_length=100)
    has_travel_itinerary: bool = False
    has_travel_approval: bool = False
    has_intermediary_contract: bool = False
    has_service_delivery_evidence: bool = False
    purpose: Optional[str] = None
    exception_reason: Optional[str] = None


class SalesExpenseClaimUpdate(BaseModel):
    """更新费用单。"""

    expense_type: Optional[str] = None
    expense_date: Optional[date] = None
    amount: Optional[Decimal] = None
    attendee_count: Optional[int] = Field(None, ge=1)
    project_id: Optional[int] = None
    customer_id: Optional[int] = None
    invoice_no: Optional[str] = Field(None, max_length=100)
    has_travel_itinerary: Optional[bool] = None
    has_travel_approval: Optional[bool] = None
    has_intermediary_contract: Optional[bool] = None
    has_service_delivery_evidence: Optional[bool] = None
    purpose: Optional[str] = None
    exception_reason: Optional[str] = None


class SalesExpenseSubmitRequest(BaseModel):
    """提交审批（红线时必填例外说明）。"""

    exception_reason: Optional[str] = None


class SalesExpenseApproveRequest(BaseModel):
    """审批请求。"""

    approved: bool = True
    approval_remark: Optional[str] = None


class SalesExpenseRedlineHitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_code: str
    severity: str
    message: str
    threshold_value: Optional[Decimal] = None
    actual_value: Optional[Decimal] = None


class SalesExpenseAuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    actor_id: int
    actor_name: Optional[str] = None
    detail: Optional[str] = None
    snapshot_json: Optional[str] = None
    created_at: Optional[datetime] = None


class SalesExpenseClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    claim_no: str
    expense_type: str
    expense_date: date
    amount: Decimal
    attendee_count: Optional[int] = None
    project_id: Optional[int] = None
    customer_id: Optional[int] = None
    project_code: Optional[str] = None
    customer_name: Optional[str] = None
    invoice_no: Optional[str] = None
    has_travel_itinerary: bool
    has_travel_approval: bool
    has_intermediary_contract: bool
    has_service_delivery_evidence: bool
    purpose: Optional[str] = None
    exception_reason: Optional[str] = None
    status: str
    has_redline: bool
    submitted_by: Optional[int] = None
    submitted_at: Optional[datetime] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    approval_remark: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    redline_hits: List[SalesExpenseRedlineHitResponse] = []
    audit_logs: List[SalesExpenseAuditLogResponse] = []


class SalesExpenseClaimListResponse(BaseModel):
    items: List[SalesExpenseClaimResponse]
    total: int
    page: int
    page_size: int


class TypeAmountItem(BaseModel):
    expense_type: str
    label: str
    amount: Decimal


class GroupAmountItem(BaseModel):
    key: str
    label: str
    amount: Decimal
    count: int
    redline_count: int


class AlertItem(BaseModel):
    claim_id: int
    claim_no: str
    expense_type: str
    amount: Decimal
    status: str
    project_code: Optional[str] = None
    customer_name: Optional[str] = None
    exception_reason: Optional[str] = None
    redlines: List[dict] = []


class SalesExpenseSummaryResponse(BaseModel):
    period: str
    total_amount: Decimal
    claim_count: int
    redline_count: int
    by_type: List[TypeAmountItem]
    groups: List[GroupAmountItem]
    alerts: List[AlertItem]
