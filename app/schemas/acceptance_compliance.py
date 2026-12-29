# -*- coding: utf-8 -*-
"""验收合规存证与带条件验收 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TimelineDates(BaseModel):
    """验收时间链日期。"""

    shipped_at: Optional[date] = Field(None, description="发货日期")
    logistics_signed_at: Optional[date] = Field(None, description="物流签收日期")
    sat_completed_at: Optional[date] = Field(None, description="现场SAT完成日期")
    customer_accepted_at: Optional[date] = Field(None, description="客户签署终验日期")


class EvidenceCreate(TimelineDates):
    """创建/更新验收合规存证。"""

    acceptance_order_id: int = Field(..., description="验收单ID")
    project_id: Optional[int] = None
    order_no: Optional[str] = None
    finance_review_note: Optional[str] = Field(
        None, description="跨期风险时的财务复核说明"
    )


class EvidenceUploadMeta(BaseModel):
    """盖章件上传元数据（文件本体走 multipart）。"""

    acceptance_order_id: int
    shipped_at: Optional[date] = None
    logistics_signed_at: Optional[date] = None
    sat_completed_at: Optional[date] = None
    customer_accepted_at: Optional[date] = None
    finance_review_note: Optional[str] = None
    project_id: Optional[int] = None
    order_no: Optional[str] = None


class EvidenceResponse(TimelineDates):
    """存证响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    acceptance_order_id: int
    project_id: Optional[int] = None
    order_no: Optional[str] = None
    uploaded_at: datetime
    document_sha256: Optional[str] = None
    original_filename: Optional[str] = None
    file_size_bytes: Optional[int] = None
    risk_flag: Optional[str] = None
    cutoff_delay_days: Optional[int] = None
    finance_review_note: Optional[str] = None
    timeline_valid: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class VerifyHashRequest(BaseModel):
    """一键验真请求（可选传入重算内容的期望哈希）。"""

    expected_sha256: Optional[str] = Field(
        None, description="若提供则与存证哈希比对；否则重算存储文件"
    )


class VerifyHashResponse(BaseModel):
    """验真结果。"""

    evidence_id: int
    matched: bool
    stored_sha256: Optional[str] = None
    computed_sha256: Optional[str] = None
    message: str


class ConditionalItemCreate(BaseModel):
    """遗留整改项创建。"""

    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = None
    due_date: Optional[date] = None
    is_blocking: bool = True
    status: str = Field(default="OPEN")


class ConditionalItemUpdate(BaseModel):
    """遗留整改项更新。"""

    title: Optional[str] = None
    description: Optional[str] = None
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = None
    due_date: Optional[date] = None
    is_blocking: Optional[bool] = None
    status: Optional[str] = None
    customer_confirm_sha256: Optional[str] = None
    customer_confirm_filename: Optional[str] = None


class ConditionalItemResponse(BaseModel):
    """遗留整改项响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    release_id: int
    title: str
    description: Optional[str] = None
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = None
    due_date: Optional[date] = None
    is_blocking: bool = True
    status: str
    customer_confirm_sha256: Optional[str] = None
    customer_confirm_filename: Optional[str] = None
    closed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ConditionalReleaseCreate(BaseModel):
    """带条件/无条件终验登记。"""

    acceptance_order_id: int
    project_id: Optional[int] = None
    acceptance_mode: str = Field(
        default="CONDITIONAL",
        description="UNCONDITIONAL 或 CONDITIONAL",
    )
    withheld_amount: Decimal = Field(default=Decimal("0.00"))
    withheld_ratio: Optional[Decimal] = None
    planned_release_date: Optional[date] = None
    items: List[ConditionalItemCreate] = Field(default_factory=list)


class ConditionalReleaseStatusUpdate(BaseModel):
    """尾款释放状态变更。"""

    release_status: str = Field(
        ..., description="WITHHELD / READY_FOR_RELEASE / RELEASED / BLOCKED"
    )
    unlock_note: Optional[str] = None


class ConditionalReleaseResponse(BaseModel):
    """尾款管控响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    acceptance_order_id: int
    project_id: Optional[int] = None
    acceptance_mode: str
    withheld_amount: Decimal
    withheld_ratio: Optional[Decimal] = None
    planned_release_date: Optional[date] = None
    release_status: str
    unlock_note: Optional[str] = None
    unlocked_at: Optional[datetime] = None
    items: List[ConditionalItemResponse] = Field(default_factory=list)
    open_blocking_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AuditLogResponse(BaseModel):
    """审计流水响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    acceptance_order_id: Optional[int] = None
    release_id: Optional[int] = None
    actor_id: Optional[int] = None
    event_type: str
    severity: str
    message: str
    detail_json: Optional[str] = None
    created_at: Optional[datetime] = None


class DashboardSummary(BaseModel):
    """合规看板汇总。"""

    evidence_total: int = 0
    cutoff_risk_count: int = 0
    timeline_invalid_count: int = 0
    conditional_total: int = 0
    withheld_count: int = 0
    ready_for_release_count: int = 0
    released_count: int = 0
    open_blocking_items: int = 0


class CutoffExportRow(BaseModel):
    """收入截止性审计底稿行。"""

    evidence_id: int
    acceptance_order_id: int
    order_no: Optional[str] = None
    project_id: Optional[int] = None
    shipped_at: Optional[date] = None
    logistics_signed_at: Optional[date] = None
    sat_completed_at: Optional[date] = None
    customer_accepted_at: Optional[date] = None
    uploaded_at: Optional[datetime] = None
    document_sha256: Optional[str] = None
    risk_flag: Optional[str] = None
    cutoff_delay_days: Optional[int] = None
    finance_review_note: Optional[str] = None
    timeline_valid: bool = True
