# -*- coding: utf-8 -*-
"""长交期齐套红绿灯 / 锁货 / 处置 Schemas。"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class LongLeadKitConfigUpdate(BaseModel):
    lead_time_threshold_days: Optional[int] = Field(None, ge=1, description="长交期阈值天数")
    buffer_days: Optional[int] = Field(None, ge=0, description="缓冲不足阈值天数")
    t14_warning_days: Optional[int] = Field(None, ge=1, description="T-14 黄灯天数")
    t7_critical_days: Optional[int] = Field(None, ge=1, description="T-7 红灯天数")
    assembly_stage_code: Optional[str] = Field(None, description="装配节点阶段编码")


class LongLeadKitConfigResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    lead_time_threshold_days: int
    buffer_days: int
    t14_warning_days: int = 14
    t7_critical_days: int = 7
    assembly_stage_code: str
    is_active: bool = True
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LongLeadMaterialMarkRequest(BaseModel):
    material_id: int
    is_long_lead: bool = True
    is_critical: bool = True
    lead_time_days_override: Optional[int] = Field(None, ge=0)
    remark: Optional[str] = None


class LongLeadMaterialMarkResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    material_id: int
    is_long_lead: bool
    is_critical: bool
    lead_time_days_override: Optional[int] = None
    remark: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ExpediteLogCreate(BaseModel):
    content: str = Field(..., min_length=1, description="跟进内容")
    action_type: str = Field("FOLLOW_UP", description="动作类型")
    promised_date: Optional[date] = None
    contact_person: Optional[str] = None
    channel: Optional[str] = None


class ExpediteLogResponse(BaseModel):
    id: int
    bottleneck_item_id: int
    project_id: Optional[int] = None
    material_id: Optional[int] = None
    action_type: str
    content: str
    promised_date: Optional[date] = None
    previous_promised_date: Optional[date] = None
    contact_person: Optional[str] = None
    channel: Optional[str] = None
    created_by: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class AlternativePlanCreate(BaseModel):
    alternative_material_id: Optional[int] = None
    alternative_material_code: Optional[str] = None
    alternative_material_name: Optional[str] = None
    alternative_supplier: Optional[str] = None
    expected_arrival_date: Optional[date] = None
    description: Optional[str] = None


class AlternativePlanResponse(BaseModel):
    id: int
    bottleneck_item_id: int
    project_id: Optional[int] = None
    original_material_id: int
    alternative_material_id: Optional[int] = None
    alternative_material_code: Optional[str] = None
    alternative_material_name: Optional[str] = None
    alternative_supplier: Optional[str] = None
    expected_arrival_date: Optional[date] = None
    status: str
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PromiseHistoryResponse(BaseModel):
    id: int
    bottleneck_item_id: int
    project_id: Optional[int] = None
    material_id: Optional[int] = None
    supplier_id: Optional[int] = None
    previous_date: Optional[date] = None
    new_date: date
    slip_days: int = 0
    reason: Optional[str] = None
    changed_by: Optional[int] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class BottleneckItemResponse(BaseModel):
    id: Optional[int] = None
    project_id: int
    material_id: int
    material_code: str
    material_name: str
    traffic_light: str
    countdown_alert: Optional[str] = None
    required_qty: float = 0
    available_qty: float = 0
    in_transit_qty: float = 0
    shortage_qty: float = 0
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    eta: Optional[str] = None
    promised_date: Optional[str] = None
    required_date: Optional[str] = None
    delay_days: int = 0
    buffer_days: Optional[int] = None
    assembly_stage_code: Optional[str] = "S5"
    workstation_code: Optional[str] = None
    purchase_order_id: Optional[int] = None
    purchase_order_no: Optional[str] = None
    buyer_id: Optional[int] = None
    buyer_name: Optional[str] = None
    has_purchase_order: bool = False
    is_kitted: bool = False
    alternative_plan: Optional[str] = None
    project_code: Optional[str] = None
    project_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class BoardFilterParams(BaseModel):
    traffic_light: Optional[str] = None
    project_id: Optional[int] = None
    buyer_id: Optional[int] = None
    min_delay_days: Optional[int] = None


class BoardResponse(BaseModel):
    summary: Dict[str, Any]
    projects: List[Dict[str, Any]]
    bottlenecks: List[Dict[str, Any]]
    filters: Dict[str, Any]


class EarlyLockCreate(BaseModel):
    project_id: int
    material_id: int
    quantity: float = Field(1, gt=0)
    workstation_code: Optional[str] = None
    target_date: Optional[date] = None
    eta: Optional[date] = None
    bom_item_id: Optional[int] = None
    purchase_request_id: Optional[int] = None
    purchase_order_id: Optional[int] = None
    lock_status: str = "PENDING"
    remark: Optional[str] = None


class EarlyLockStatusUpdate(BaseModel):
    lock_status: str
    eta: Optional[date] = None
    purchase_order_id: Optional[int] = None
    purchase_request_id: Optional[int] = None
    remark: Optional[str] = None


class EarlyLockResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    lock_no: str
    project_id: int
    workstation_code: Optional[str] = None
    material_id: int
    material_code: str
    material_name: str
    quantity: float
    target_date: Optional[date] = None
    eta: Optional[date] = None
    lock_status: str
    purchase_request_id: Optional[int] = None
    purchase_order_id: Optional[int] = None
    purchase_order_no: Optional[str] = None
    bom_item_id: Optional[int] = None
    is_manual: bool = True
    remark: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class DispositionCreate(BaseModel):
    disposition_type: str = Field(..., description="SUBSTITUTE 或 EXPEDITE")
    project_id: int
    material_id: int
    bottleneck_item_id: Optional[int] = None
    bom_item_id: Optional[int] = None
    workstation_code: Optional[str] = None
    traffic_light: Optional[str] = None
    alternative_material_id: Optional[int] = None
    alternative_material_code: Optional[str] = None
    alternative_material_name: Optional[str] = None
    tech_impact: Optional[str] = None
    expedite_method: Optional[str] = None
    expedite_fee: Optional[float] = Field(None, ge=0)
    new_eta: Optional[date] = None
    reason: Optional[str] = None


class DispositionDecide(BaseModel):
    approve: bool
    comment: Optional[str] = None


class DispositionResponse(BaseModel):
    id: int
    tenant_id: Optional[int] = None
    disposition_no: str
    disposition_type: str
    project_id: int
    bottleneck_item_id: Optional[int] = None
    material_id: int
    bom_item_id: Optional[int] = None
    workstation_code: Optional[str] = None
    traffic_light: Optional[str] = None
    alternative_material_id: Optional[int] = None
    alternative_material_code: Optional[str] = None
    alternative_material_name: Optional[str] = None
    tech_impact: Optional[str] = None
    expedite_method: Optional[str] = None
    expedite_fee: Optional[float] = None
    new_eta: Optional[date] = None
    status: str
    reason: Optional[str] = None
    requested_by: Optional[int] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    approval_comment: Optional[str] = None
    project_cost_id: Optional[int] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
