# -*- coding: utf-8 -*-
"""装配联调与装箱发运闭环 schemas。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AssemblyTaskCreate(BaseModel):
    project_id: int
    machine_id: Optional[int] = None
    workshop_id: Optional[int] = None
    station_name: Optional[str] = Field(None, max_length=100)
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = Field(None, max_length=100)
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    remark: Optional[str] = None


class AssemblyTaskUpdate(BaseModel):
    station_name: Optional[str] = Field(None, max_length=100)
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = Field(None, max_length=100)
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    actual_start: Optional[date] = None
    actual_end: Optional[date] = None
    progress_pct: Optional[int] = Field(None, ge=0, le=100)
    remark: Optional[str] = None


class AssemblyAdvanceRequest(BaseModel):
    target_stage: Optional[str] = Field(
        None,
        pattern="^(KIT_READY|MECHANICAL_ASSEMBLY|ELECTRICAL_WIRING|IN_HOUSE_COMMISSIONING|FAT_READY)$",
    )
    remark: Optional[str] = None


class BlockerCreate(BaseModel):
    blocker_type: str = Field(
        ...,
        pattern="^(MATERIAL_SHORTAGE|DESIGN_ISSUE|OUTSOURCING_REWORK)$",
    )
    title: str = Field(..., max_length=200)
    description: Optional[str] = None
    station_name: Optional[str] = Field(None, max_length=100)
    linked_issue_id: Optional[int] = None
    linked_ref: Optional[str] = Field(None, max_length=100)


class BlockerResolve(BaseModel):
    resolution_note: Optional[str] = None
    linked_issue_id: Optional[int] = None
    linked_ref: Optional[str] = Field(None, max_length=100)


class BlockerResponse(BaseModel):
    id: int
    task_id: int
    blocker_type: str
    title: str
    description: Optional[str] = None
    station_name: Optional[str] = None
    status: str
    linked_issue_id: Optional[int] = None
    linked_ref: Optional[str] = None
    reported_by: Optional[int] = None
    reported_at: Optional[datetime] = None
    resolved_by: Optional[int] = None
    resolved_at: Optional[datetime] = None
    resolution_note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AssemblyTaskResponse(BaseModel):
    id: int
    task_no: str
    project_id: int
    machine_id: Optional[int] = None
    workshop_id: Optional[int] = None
    station_name: Optional[str] = None
    stage: str
    status: str
    progress_pct: int
    owner_user_id: Optional[int] = None
    owner_name: Optional[str] = None
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    actual_start: Optional[date] = None
    actual_end: Optional[date] = None
    predicted_fat_ready_date: Optional[date] = None
    remark: Optional[str] = None
    blockers: List[BlockerResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class PackingItemCreate(BaseModel):
    category: str = Field(
        ...,
        pattern="^(MAIN_EQUIPMENT|PARTS_BOX|SPARE_PARTS|SPECIAL_FIXTURE|TECH_DOCS)$",
    )
    item_name: str = Field(..., max_length=200)
    box_no: Optional[str] = Field(None, max_length=50)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit: str = Field(default="PCS", max_length=20)
    gross_weight_kg: Optional[Decimal] = None
    net_weight_kg: Optional[Decimal] = None
    length_cm: Optional[Decimal] = None
    width_cm: Optional[Decimal] = None
    height_cm: Optional[Decimal] = None
    checked_by_name: Optional[str] = Field(None, max_length=100)
    remark: Optional[str] = None
    sort_order: int = 0


class PackingItemResponse(BaseModel):
    id: int
    shipment_id: int
    category: str
    item_name: str
    box_no: Optional[str] = None
    quantity: Decimal
    unit: Optional[str] = None
    gross_weight_kg: Optional[Decimal] = None
    net_weight_kg: Optional[Decimal] = None
    length_cm: Optional[Decimal] = None
    width_cm: Optional[Decimal] = None
    height_cm: Optional[Decimal] = None
    checked_by_name: Optional[str] = None
    checked_at: Optional[datetime] = None
    remark: Optional[str] = None
    sort_order: int = 0

    model_config = ConfigDict(from_attributes=True)


class ShipmentCreate(BaseModel):
    project_id: int
    machine_id: Optional[int] = None
    remark: Optional[str] = None
    packing_items: List[PackingItemCreate] = Field(default_factory=list)


class ShipmentShipRequest(BaseModel):
    carrier_name: str = Field(..., max_length=100)
    tracking_no: str = Field(..., max_length=100)
    ship_date: Optional[date] = None
    eta_date: Optional[date] = None


class ShipmentArriveRequest(BaseModel):
    arrived_at: Optional[datetime] = None


class ShipmentSignRequest(BaseModel):
    signed_by_name: str = Field(..., max_length=100)
    signed_at: Optional[datetime] = None
    damage_note: Optional[str] = None
    create_field_task: bool = True


class FinanceOverrideRequest(BaseModel):
    reason: str = Field(..., min_length=3)
    tech_override: bool = False


class ShipmentResponse(BaseModel):
    id: int
    shipment_no: str
    project_id: int
    machine_id: Optional[int] = None
    status: str
    tech_gate_passed: bool
    tech_gate_message: Optional[str] = None
    tech_override_active: bool = False
    finance_gate_passed: bool
    finance_gate_message: Optional[str] = None
    finance_arrears_amount: Decimal = Decimal("0")
    finance_override_active: bool = False
    finance_override_reason: Optional[str] = None
    finance_override_by: Optional[int] = None
    finance_override_at: Optional[datetime] = None
    carrier_name: Optional[str] = None
    tracking_no: Optional[str] = None
    ship_date: Optional[date] = None
    eta_date: Optional[date] = None
    arrived_at: Optional[datetime] = None
    signed_by_name: Optional[str] = None
    signed_at: Optional[datetime] = None
    damage_note: Optional[str] = None
    field_ready: bool = False
    field_task_id: Optional[int] = None
    remark: Optional[str] = None
    packing_items: List[PackingItemResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
