# -*- coding: utf-8 -*-
"""现场调试闭环 Pydantic schemas。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChecklistItemCreate(BaseModel):
    item_code: str = Field(..., max_length=50)
    item_name: str = Field(..., max_length=200)
    item_group: str = Field(default="GENERAL", max_length=40)
    sort_order: int = 0


class ChecklistItemUpdate(BaseModel):
    result_status: str = Field(..., pattern="^(PENDING|PASS|FAIL|RECTIFYING)$")
    photo_urls: Optional[str] = None
    signed_by: Optional[str] = None
    is_signed: Optional[bool] = None
    remark: Optional[str] = None


class ChecklistItemResponse(BaseModel):
    id: int
    task_id: int
    item_code: str
    item_name: str
    item_group: str
    result_status: str
    photo_urls: Optional[str] = None
    signed_by: Optional[str] = None
    signed_at: Optional[datetime] = None
    is_signed: bool = False
    remark: Optional[str] = None
    sort_order: int = 0

    model_config = ConfigDict(from_attributes=True)


class TaskCreate(BaseModel):
    customer_name: str = Field(..., max_length=200)
    project_name: Optional[str] = Field(None, max_length=200)
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    phase: str = Field(default="SAT", pattern="^(FAT|SAT|FIELD)$")
    address: str = Field(..., max_length=500)
    assigned_to: Optional[str] = None
    assigned_user_id: Optional[int] = None
    scheduled_date: Optional[date] = None
    labor_budget_hours: Decimal = Field(default=Decimal("0"), ge=0)
    travel_budget_amount: Decimal = Field(default=Decimal("0"), ge=0)
    checklist_items: List[ChecklistItemCreate] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    status: Optional[str] = Field(
        None, pattern="^(pending|in_progress|completed|cancelled)$"
    )
    assigned_to: Optional[str] = None
    assigned_user_id: Optional[int] = None
    scheduled_date: Optional[date] = None
    progress: Optional[int] = Field(None, ge=0, le=100)
    progress_note: Optional[str] = None
    labor_budget_hours: Optional[Decimal] = Field(None, ge=0)
    travel_budget_amount: Optional[Decimal] = Field(None, ge=0)


class IssueCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    description: str
    category: str = Field(
        default="MECHANICAL",
        pattern="^(MECHANICAL|ELECTRICAL|SOFTWARE|PROCESS|CUSTOMER_SITE)$",
    )
    responsible_dept: Optional[str] = None
    photo_url: Optional[str] = None
    attachment_urls: Optional[str] = None
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    machine_model: Optional[str] = None
    module_tag: Optional[str] = None
    # Phase1：可选关联标准模块版本
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    mark_non_module: bool = False


class IssueClose(BaseModel):
    resolution_note: Optional[str] = None
    root_cause: Optional[str] = None
    solution: Optional[str] = None
    deposit_knowledge: bool = False
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    mark_non_module: bool = False


class IssueEcnRequest(BaseModel):
    ecn_title: Optional[str] = None
    ecn_type: str = Field(default="DESIGN", max_length=50)
    change_reason: Optional[str] = None
    change_description: Optional[str] = None
    change_scope: Optional[str] = None
    priority: Optional[str] = "NORMAL"
    urgency: Optional[str] = "NORMAL"
    link_existing_ecn_id: Optional[int] = None
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    mark_non_module: bool = False


class TimeExpenseCreate(BaseModel):
    expense_date: date
    labor_hours: Decimal = Field(default=Decimal("0"), ge=0)
    travel_transport: Decimal = Field(default=Decimal("0"), ge=0)
    travel_lodging: Decimal = Field(default=Decimal("0"), ge=0)
    travel_allowance: Decimal = Field(default=Decimal("0"), ge=0)
    travel_other: Decimal = Field(default=Decimal("0"), ge=0)
    remark: Optional[str] = None


class ConfirmationCreate(BaseModel):
    signer_name: str = Field(..., max_length=100)
    signature_image: Optional[str] = None
    site_photo_urls: Optional[str] = None
    signed_at: Optional[datetime] = None
    remark: Optional[str] = None
    link_acceptance_order_id: Optional[int] = None


class KnowledgeSearchParams(BaseModel):
    keyword: Optional[str] = None
    machine_model: Optional[str] = None
    category: Optional[str] = None
