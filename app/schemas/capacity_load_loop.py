# -*- coding: utf-8 -*-
"""产能负荷闭环 schemas。"""

from datetime import date
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DisciplineProfileUpsert(BaseModel):
    engineer_id: int
    primary_discipline: str
    department_id: Optional[int] = None
    secondary_disciplines: Optional[List[str]] = None


class WeeklyAvailabilityUpsert(BaseModel):
    engineer_id: int
    week_start: date
    base_hours: float = 40
    leave_hours: float = 0
    non_project_hours: float = 0
    remark: Optional[str] = None


class WeekAllocationUpsert(BaseModel):
    engineer_id: int
    project_id: int
    discipline: str
    week_start: date
    planned_hours: float
    is_field_trip: bool = False
    remark: Optional[str] = None


class WhatIfDisciplineHours(BaseModel):
    discipline: str
    total_hours: Optional[float] = None
    hours_per_week: Optional[float] = None


class WhatIfRequest(BaseModel):
    start_week: date
    end_week: date
    discipline_hours: List[WhatIfDisciplineHours] = Field(default_factory=list)
    weeks: int = 8
    department_id: Optional[int] = None


class StaffingCreateRequest(BaseModel):
    request_type: str = Field(..., description="INTERNAL_TRANSFER / EXTERNAL_OUTSOURCE")
    discipline: str
    to_project_id: int
    week_start: date
    week_end: date
    hours_per_week: float
    reason: str
    idempotency_key: str
    engineer_id: Optional[int] = None
    from_project_id: Optional[int] = None
    from_department_id: Optional[int] = None
    to_department_id: Optional[int] = None
    is_field_trip: bool = False
    estimated_cost: Optional[float] = None
    vendor_name: Optional[str] = None
    conflict_id: Optional[int] = None
    auto_submit: bool = True


class StaffingApproveRequest(BaseModel):
    approved: bool = True
    note: Optional[str] = None
    auto_execute: bool = True


class StaffingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_no: str
    request_type: str
    status: str
    engineer_id: Optional[int] = None
    discipline: str
    from_project_id: Optional[int] = None
    to_project_id: int
    week_start: date
    week_end: date
    hours_per_week: float
    estimated_cost: Optional[float] = None
    vendor_name: Optional[str] = None
    reason: str
    conflict_id: Optional[int] = None


class HeatmapQuery(BaseModel):
    weeks: int = 8
    anchor: Optional[date] = None
    discipline: Optional[str] = None
    department_id: Optional[int] = None
    project_id: Optional[int] = None


class GenericDictResponse(BaseModel):
    data: Dict[str, Any]
