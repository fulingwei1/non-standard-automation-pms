# -*- coding: utf-8 -*-
"""发出商品台账与存货盘点/函证 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------- 发出商品台账 ----------


class ShippedGoodsLedgerCreate(BaseModel):
    equipment_name: str = Field(..., min_length=1, max_length=200)
    customer_name: str = Field(..., min_length=1, max_length=200)
    book_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    ship_date: date
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    customer_id: Optional[int] = None
    delivery_order_id: Optional[int] = None
    project_code: Optional[str] = None
    machine_code: Optional[str] = None
    site_address: Optional[str] = None
    site_keeper: Optional[str] = None
    is_demo_loan: bool = False
    demo_due_date: Optional[date] = None
    notes: Optional[str] = None


class ShippedGoodsLedgerUpdate(BaseModel):
    equipment_name: Optional[str] = None
    customer_name: Optional[str] = None
    book_amount: Optional[Decimal] = None
    receive_date: Optional[date] = None
    site_address: Optional[str] = None
    site_keeper: Optional[str] = None
    site_days: Optional[int] = None
    is_demo_loan: Optional[bool] = None
    demo_due_date: Optional[date] = None
    demo_reminder_status: Optional[str] = None
    notes: Optional[str] = None


class ShippedGoodsLedgerAdvance(BaseModel):
    target_status: str = Field(
        ...,
        description="目标状态: IN_TRANSIT/SITE_STORED/OVERDUE/FINAL_ACCEPTED",
    )
    receive_date: Optional[date] = None
    site_address: Optional[str] = None
    site_keeper: Optional[str] = None
    site_days: Optional[int] = None
    final_accept_date: Optional[date] = None
    as_of_date: Optional[date] = Field(None, description="用于计算超期级别的基准日")


class ShippedGoodsLedgerWriteOff(BaseModel):
    write_off_amount: Decimal = Field(..., ge=0)
    final_accept_date: Optional[date] = None
    notes: Optional[str] = None


class ShippedGoodsLedgerResponse(BaseModel):
    id: int
    tenant_id: int
    ledger_no: str
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    customer_id: Optional[int] = None
    delivery_order_id: Optional[int] = None
    project_code: Optional[str] = None
    machine_code: Optional[str] = None
    equipment_name: str
    customer_name: str
    book_amount: Decimal
    status: str
    ship_date: date
    receive_date: Optional[date] = None
    site_address: Optional[str] = None
    site_keeper: Optional[str] = None
    site_days: Optional[int] = None
    is_demo_loan: bool
    demo_due_date: Optional[date] = None
    demo_reminder_status: Optional[str] = None
    overdue_level: str
    final_accept_date: Optional[date] = None
    write_off_amount: Optional[Decimal] = None
    notes: Optional[str] = None
    created_by: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------- 函证 ----------


class ConfirmationCampaignCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    balance_sheet_date: date
    notes: Optional[str] = None


class ConfirmationCampaignResponse(BaseModel):
    id: int
    tenant_id: int
    campaign_no: str
    title: str
    balance_sheet_date: date
    status: str
    notes: Optional[str] = None
    created_by: Optional[int] = None
    letter_count: Optional[int] = None
    pending_count: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConfirmationLetterUpdate(BaseModel):
    send_date: Optional[date] = None
    reply_status: Optional[str] = None
    reply_date: Optional[date] = None
    confirmed_amount: Optional[Decimal] = None
    alternative_evidence: Optional[str] = None
    mismatch_note: Optional[str] = None


class ConfirmationLetterResponse(BaseModel):
    id: int
    tenant_id: int
    campaign_id: int
    ledger_id: Optional[int] = None
    customer_id: Optional[int] = None
    customer_name: str
    letter_no: str
    send_date: Optional[date] = None
    reply_status: str
    reply_date: Optional[date] = None
    book_amount: Decimal
    confirmed_amount: Optional[Decimal] = None
    alternative_evidence: Optional[str] = None
    mismatch_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------- 盘点 ----------


class StockCountLineCreate(BaseModel):
    material_name: str = Field(..., min_length=1, max_length=200)
    material_code: Optional[str] = None
    location: Optional[str] = None
    book_qty: Decimal = Field(default=Decimal("0"))
    counted_qty: Decimal = Field(default=Decimal("0"))
    unit_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    remark: Optional[str] = None


class StockCountTaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    count_type: str = Field(default="FULL")
    count_date: date
    warehouse_name: Optional[str] = None
    notes: Optional[str] = None
    lines: List[StockCountLineCreate] = Field(default_factory=list)


class StockCountLineResponse(BaseModel):
    id: int
    task_id: int
    material_code: Optional[str] = None
    material_name: str
    location: Optional[str] = None
    book_qty: Decimal
    counted_qty: Decimal
    unit_cost: Decimal
    diff_qty: Decimal
    diff_amount: Decimal
    remark: Optional[str] = None

    class Config:
        from_attributes = True


class StockCountTaskResponse(BaseModel):
    id: int
    tenant_id: int
    task_no: str
    title: str
    count_type: str
    count_date: date
    warehouse_name: Optional[str] = None
    status: str
    notes: Optional[str] = None
    created_by: Optional[int] = None
    line_count: Optional[int] = None
    total_diff_amount: Optional[Decimal] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class StockCountVarianceResponse(BaseModel):
    id: int
    tenant_id: int
    task_id: int
    variance_no: str
    total_diff_amount: Decimal
    status: str
    warehouse_reviewer_id: Optional[int] = None
    finance_approver_id: Optional[int] = None
    warehouse_reviewed_at: Optional[datetime] = None
    finance_approved_at: Optional[datetime] = None
    reject_reason: Optional[str] = None
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class VarianceActionRequest(BaseModel):
    note: Optional[str] = None
    reject_reason: Optional[str] = None


class ApprovalLogResponse(BaseModel):
    id: int
    variance_id: int
    actor_id: int
    action: str
    from_status: Optional[str] = None
    to_status: str
    note: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DashboardSummaryResponse(BaseModel):
    shipped_goods_total_amount: Decimal
    overdue_180_count: int
    pending_reply_customers: int
    pending_variance_amount: Decimal
    open_ledger_count: int
    demo_reminder_count: int
