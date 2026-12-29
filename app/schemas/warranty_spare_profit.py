# -*- coding: utf-8 -*-
"""质保边界与售后备件盈利 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChargeBoundaryRequest(BaseModel):
    machine_id: Optional[int] = None
    project_id: Optional[int] = None
    problem_type: Optional[str] = None
    is_consumable: bool = False
    as_of: Optional[date] = None


class ChargeBoundaryOut(BaseModel):
    charge_boundary: str
    charge_required: bool
    is_warranty_free: bool
    reason: str
    warranty_status: str
    machine_id: Optional[int] = None
    project_id: Optional[int] = None
    ledger_id: Optional[int] = None
    warranty_start: Optional[str] = None
    warranty_end: Optional[str] = None
    as_of: str


class EquipmentWarrantyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    machine_id: int
    customer_id: Optional[int] = None
    final_acceptance_date: Optional[date] = None
    warranty_months: int
    warranty_start: date
    warranty_end: date
    status: str
    days_to_expiry: Optional[int] = None
    source: Optional[str] = None
    remark: Optional[str] = None


class SyncProjectWarrantiesRequest(BaseModel):
    as_of: Optional[date] = None


class QuoteLineIn(BaseModel):
    line_type: str = Field(..., description="SERVICE_DAY/TRAVEL/SPARE_PART/OTHER")
    item_code: Optional[str] = None
    item_name: str
    quantity: Decimal = Decimal("1")
    unit: str = "EA"
    unit_sale_price: Decimal = Decimal("0")
    unit_cost: Decimal = Decimal("0")
    spare_part_id: Optional[int] = None
    remark: Optional[str] = None


class QuoteCreate(BaseModel):
    project_id: int
    machine_id: Optional[int] = None
    customer_id: Optional[int] = None
    ticket_id: Optional[int] = None
    field_service_id: Optional[int] = None
    charge_boundary: str
    title: str = "有偿售后报价"
    remark: Optional[str] = None
    lines: List[QuoteLineIn]


class QuoteLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    line_type: str
    item_code: Optional[str] = None
    item_name: str
    quantity: Decimal
    unit: Optional[str] = None
    unit_sale_price: Decimal
    unit_cost: Decimal
    sale_amount: Decimal
    cost_amount: Decimal
    spare_part_id: Optional[int] = None
    remark: Optional[str] = None


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quote_no: str
    project_id: int
    machine_id: Optional[int] = None
    customer_id: Optional[int] = None
    ticket_id: Optional[int] = None
    charge_boundary: str
    title: str
    status: str
    payment_status: str
    service_days_amount: Decimal
    travel_amount: Decimal
    spare_parts_sale_amount: Decimal
    spare_parts_cost_amount: Decimal
    total_sale_amount: Decimal
    total_cost_amount: Decimal
    gross_profit: Decimal
    gross_margin_pct: Decimal
    customer_confirmed_at: Optional[datetime] = None
    fulfilled_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None
    paid_amount: Decimal
    remark: Optional[str] = None
    lines: List[QuoteLineOut] = []


class PaymentIn(BaseModel):
    amount: Decimal = Field(..., gt=0)


class WearPartCreate(BaseModel):
    project_id: int
    machine_id: int
    customer_id: Optional[int] = None
    part_code: str
    part_name: str
    part_category: Optional[str] = None
    spec: Optional[str] = None
    quantity_per_machine: int = 1
    replace_cycle_days: int = Field(..., gt=0)
    last_replaced_at: Optional[date] = None
    next_due_date: Optional[date] = None
    unit_sale_price: Decimal = Decimal("0")
    unit_cost: Decimal = Decimal("0")
    remark: Optional[str] = None


class WearPartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    machine_id: int
    customer_id: Optional[int] = None
    part_code: str
    part_name: str
    part_category: Optional[str] = None
    spec: Optional[str] = None
    quantity_per_machine: int
    replace_cycle_days: int
    last_replaced_at: Optional[date] = None
    next_due_date: date
    unit_sale_price: Decimal
    unit_cost: Decimal
    remark: Optional[str] = None


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    wear_part_id: int
    project_id: int
    machine_id: int
    customer_id: Optional[int] = None
    due_date: date
    remind_date: date
    status: str
    assigned_to: Optional[int] = None
    followed_at: Optional[datetime] = None
    converted_quote_id: Optional[int] = None
    note: Optional[str] = None


class FollowReminderIn(BaseModel):
    note: Optional[str] = None


class ConvertReminderIn(BaseModel):
    quote_id: int
