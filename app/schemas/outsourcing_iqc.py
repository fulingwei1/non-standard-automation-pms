# -*- coding: utf-8 -*-
"""外协机加进度 / IQC / 绩效 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class MachiningTrackCreate(BaseModel):
    order_id: int
    project_id: int
    vendor_id: int
    order_item_id: Optional[int] = None
    part_name: Optional[str] = Field(default=None, max_length=200)
    drawing_no: Optional[str] = Field(default=None, max_length=100)
    drawing_version: Optional[str] = Field(default=None, max_length=40)
    quantity: Optional[Decimal] = None
    promised_date: date
    delay_reason: Optional[str] = None


class StageAdvanceRequest(BaseModel):
    target_stage: str = Field(..., max_length=40)
    completed_at: Optional[datetime] = None
    delay_reason: Optional[str] = None
    remark: Optional[str] = None


class IqcInspectionCreate(BaseModel):
    order_id: int
    project_id: int
    vendor_id: int
    delivery_id: Optional[int] = None
    track_id: Optional[int] = None
    drawing_no: Optional[str] = Field(default=None, max_length=100)
    drawing_version: Optional[str] = Field(default=None, max_length=40)
    inspect_qty: Decimal
    qualified_qty: Decimal = Decimal("0")
    rejected_qty: Decimal = Decimal("0")
    defect_category: Optional[str] = Field(default=None, max_length=40)
    defect_description: Optional[str] = None
    inspect_result: Optional[str] = Field(default=None, max_length=20)
    is_first_pass: bool = True
    remark: Optional[str] = None


class IqcDispositionCreate(BaseModel):
    disposition_type: str = Field(..., max_length=30)
    deviation_note: Optional[str] = None
    rework_requirement: Optional[str] = None
    rework_due_date: Optional[date] = None
    rework_cost: Optional[Decimal] = Decimal("0")
    cost_amount: Decimal = Decimal("0")
    cost_party: str = Field(..., max_length=30)
    supplier_share_amount: Optional[Decimal] = None
    remark: Optional[str] = None


class ConcessionApproveRequest(BaseModel):
    engineering_sign: str = Field(..., min_length=1, max_length=120)
    remark: Optional[str] = None


class PerfEvaluateRequest(BaseModel):
    period_type: str = Field(default="MONTH", max_length=10)
    period_key: str = Field(..., max_length=20)
    vendor_ids: Optional[List[int]] = None


class MachiningTrackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_no: str
    order_id: int
    project_id: int
    vendor_id: int
    current_stage: str
    promised_date: date
    alert_level: str
    status: str
    part_name: Optional[str] = None
    drawing_no: Optional[str] = None
    drawing_version: Optional[str] = None
