# -*- coding: utf-8 -*-
"""FAT/SAT 点检模块 Pydantic schemas。"""

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TemplateItemCreate(BaseModel):
    item_code: str = Field(..., max_length=50)
    item_name: str = Field(..., max_length=200)
    item_group: str = Field(..., max_length=40)
    standard_value: Optional[str] = None
    check_method: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    unit: Optional[str] = None
    is_blocker: bool = False
    sort_order: int = 0


class TemplateItemUpdate(BaseModel):
    item_name: Optional[str] = None
    item_group: Optional[str] = None
    standard_value: Optional[str] = None
    check_method: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    unit: Optional[str] = None
    is_blocker: Optional[bool] = None
    sort_order: Optional[int] = None


class TemplateItemResponse(TemplateItemCreate):
    id: int
    template_id: int

    model_config = ConfigDict(from_attributes=True)


class TemplateCreate(BaseModel):
    template_code: str = Field(..., max_length=50)
    template_name: str = Field(..., max_length=200)
    checklist_type: str = Field(..., pattern="^(FAT|SAT)$")
    equipment_type: str = Field(..., max_length=80)
    version: str = "1.0"
    description: Optional[str] = None
    items: List[TemplateItemCreate] = Field(default_factory=list)


class TemplateUpdate(BaseModel):
    template_name: Optional[str] = None
    equipment_type: Optional[str] = None
    version: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


class TemplateResponse(BaseModel):
    id: int
    template_code: str
    template_name: str
    checklist_type: str
    equipment_type: str
    version: str
    description: Optional[str] = None
    is_active: bool
    items: List[TemplateItemResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class RunCreate(BaseModel):
    project_id: int
    machine_id: Optional[int] = None
    template_id: int
    planned_date: Optional[date] = None
    remark: Optional[str] = None


class ResultUpdate(BaseModel):
    actual_value: Optional[str] = None
    result_status: str = Field(..., pattern="^(PASS|FAIL|NA)$")
    photo_urls: Optional[str] = None
    remark: Optional[str] = None
    assignee_id: Optional[int] = None
    due_date: Optional[date] = None


class ResultResponse(BaseModel):
    id: int
    run_id: int
    item_code: str
    item_name: str
    item_group: str
    standard_value: Optional[str] = None
    actual_value: Optional[str] = None
    unit: Optional[str] = None
    result_status: str
    is_blocker: bool
    photo_urls: Optional[str] = None
    checked_by: Optional[int] = None
    checked_at: Optional[datetime] = None
    remark: Optional[str] = None
    sort_order: int

    model_config = ConfigDict(from_attributes=True)


class RunResponse(BaseModel):
    id: int
    run_no: str
    project_id: int
    machine_id: Optional[int] = None
    template_id: int
    checklist_type: str
    equipment_type: str
    status: str
    planned_date: Optional[date] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    remark: Optional[str] = None
    results: List[ResultResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class DefectUpdate(BaseModel):
    assignee_id: Optional[int] = None
    due_date: Optional[date] = None
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(OPEN|IN_PROGRESS)$")


class DefectClose(BaseModel):
    recheck_conclusion: str = Field(..., min_length=1)
    result_status: str = Field("PASS", pattern="^(PASS|FAIL|NA)$")


class DefectResponse(BaseModel):
    id: int
    defect_no: str
    run_id: int
    result_id: int
    title: str
    description: Optional[str] = None
    is_blocker: bool
    status: str
    assignee_id: Optional[int] = None
    due_date: Optional[date] = None
    closed_at: Optional[datetime] = None
    recheck_conclusion: Optional[str] = None
    rechecked_by: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class InternalSignRequest(BaseModel):
    signature_note: str = Field(..., min_length=1, max_length=200)


class CustomerSignRequest(BaseModel):
    customer_signer_name: str = Field(..., min_length=1, max_length=100)
    signature_note: str = Field(..., min_length=1, max_length=200)


class ReleaseResponse(BaseModel):
    id: int
    release_no: str
    run_id: int
    checklist_type: str
    status: str
    internal_signer_id: Optional[int] = None
    internal_signed_at: Optional[datetime] = None
    internal_signature_digest: Optional[str] = None
    customer_signer_name: Optional[str] = None
    customer_signed_at: Optional[datetime] = None
    customer_signature_digest: Optional[str] = None
    released_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class GateCheckResponse(BaseModel):
    project_id: int
    checklist_type: str
    allowed: bool
    risk_level: str
    message: str
    open_blocker_count: int = 0
    released_run_id: Optional[int] = None
    latest_run_id: Optional[int] = None
    latest_run_status: Optional[str] = None
