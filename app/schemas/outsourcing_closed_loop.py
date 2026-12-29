# -*- coding: utf-8 -*-
"""外协闭环 Schema：发料、质检入库与对账。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class IssueItemCreate(BaseModel):
    """发料明细创建。"""

    item_no: Optional[int] = None
    material_id: Optional[int] = None
    material_code: Optional[str] = Field(default=None, max_length=50)
    material_name: Optional[str] = Field(default=None, max_length=200)
    drawing_no: Optional[str] = Field(default=None, max_length=100)
    part_no: Optional[str] = Field(default=None, max_length=100)
    unit: str = Field(default="件", max_length=20)
    quantity: Decimal
    weight: Optional[Decimal] = None
    batch_no: Optional[str] = Field(default=None, max_length=50)
    project_id: Optional[int] = None
    remark: Optional[str] = None


class IssueItemResponse(BaseModel):
    """发料明细响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    issue_id: int
    item_no: int
    material_id: Optional[int] = None
    material_code: Optional[str] = None
    material_name: Optional[str] = None
    drawing_no: Optional[str] = None
    part_no: Optional[str] = None
    unit: Optional[str] = None
    quantity: Decimal
    weight: Optional[Decimal] = None
    batch_no: Optional[str] = None
    project_id: Optional[int] = None
    returned_qty: Decimal = Decimal("0")
    consumed_qty: Decimal = Decimal("0")
    balance_qty: Decimal = Decimal("0")
    remark: Optional[str] = None


class IssueCreate(BaseModel):
    """发料单创建。"""

    order_id: int
    project_id: int
    vendor_id: int
    process_type: Optional[str] = Field(default=None, max_length=30)
    issue_date: Optional[date] = None
    remark: Optional[str] = None
    items: List[IssueItemCreate] = Field(default_factory=list)


class IssueUpdate(BaseModel):
    """发料单更新（仅草稿可改明细）。"""

    process_type: Optional[str] = Field(default=None, max_length=30)
    issue_date: Optional[date] = None
    remark: Optional[str] = None
    items: Optional[List[IssueItemCreate]] = None


class IssueResponse(BaseModel):
    """发料单响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    issue_no: str
    order_id: int
    project_id: int
    vendor_id: int
    process_type: Optional[str] = None
    issue_date: Optional[date] = None
    status: str
    remark: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    items: List[IssueItemResponse] = Field(default_factory=list)


class WipLedgerItem(BaseModel):
    """在制发料台账行。"""

    model_config = ConfigDict(from_attributes=True)

    issue_id: int
    issue_no: str
    issue_item_id: int
    order_id: int
    project_id: int
    vendor_id: int
    material_code: Optional[str] = None
    material_name: Optional[str] = None
    drawing_no: Optional[str] = None
    part_no: Optional[str] = None
    quantity: Decimal
    returned_qty: Decimal
    consumed_qty: Decimal
    balance_qty: Decimal
    status: str


class QcItemCreate(BaseModel):
    """质检入库明细创建。"""

    issue_item_id: Optional[int] = None
    drawing_no: Optional[str] = Field(default=None, max_length=100)
    part_no: Optional[str] = Field(default=None, max_length=100)
    material_code: Optional[str] = Field(default=None, max_length=50)
    material_name: Optional[str] = Field(default=None, max_length=200)
    received_qty: Decimal = Decimal("0")
    qualified_qty: Decimal = Decimal("0")
    defective_qty: Decimal = Decimal("0")
    rework_qty: Decimal = Decimal("0")
    scrap_qty: Decimal = Decimal("0")
    scrap_deduction: Decimal = Decimal("0")
    writeoff_qty: Optional[Decimal] = None


class QcItemResponse(BaseModel):
    """质检入库明细响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    inbound_id: int
    issue_item_id: Optional[int] = None
    drawing_no: Optional[str] = None
    part_no: Optional[str] = None
    material_code: Optional[str] = None
    material_name: Optional[str] = None
    received_qty: Decimal = Decimal("0")
    qualified_qty: Decimal = Decimal("0")
    defective_qty: Decimal = Decimal("0")
    rework_qty: Decimal = Decimal("0")
    scrap_qty: Decimal = Decimal("0")
    scrap_deduction: Decimal = Decimal("0")
    writeoff_qty: Decimal = Decimal("0")


class QcInboundCreate(BaseModel):
    """质检入库单创建。"""

    order_id: int
    project_id: int
    vendor_id: int
    issue_id: Optional[int] = None
    expected_return_date: Optional[date] = None
    actual_return_date: Optional[date] = None
    voucher_path: Optional[str] = Field(default=None, max_length=500)
    inspect_result: Optional[str] = Field(default=None, max_length=20)
    remark: Optional[str] = None
    items: List[QcItemCreate] = Field(default_factory=list)


class QcInboundUpdate(BaseModel):
    """质检入库单更新（仅草稿）。"""

    issue_id: Optional[int] = None
    expected_return_date: Optional[date] = None
    actual_return_date: Optional[date] = None
    voucher_path: Optional[str] = Field(default=None, max_length=500)
    inspect_result: Optional[str] = Field(default=None, max_length=20)
    remark: Optional[str] = None
    items: Optional[List[QcItemCreate]] = None


class QcInboundResponse(BaseModel):
    """质检入库单响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    inbound_no: str
    order_id: int
    project_id: int
    vendor_id: int
    issue_id: Optional[int] = None
    expected_return_date: Optional[date] = None
    actual_return_date: Optional[date] = None
    overdue_days: int = 0
    qualified_qty: Decimal = Decimal("0")
    defective_qty: Decimal = Decimal("0")
    rework_qty: Decimal = Decimal("0")
    scrap_qty: Decimal = Decimal("0")
    scrap_deduction: Decimal = Decimal("0")
    voucher_path: Optional[str] = None
    inspect_result: Optional[str] = None
    status: str
    remark: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    items: List[QcItemResponse] = Field(default_factory=list)


class ReconciliationItemResponse(BaseModel):
    """对账明细响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    reconciliation_id: int
    order_id: Optional[int] = None
    inbound_id: Optional[int] = None
    description: Optional[str] = None
    process_fee: Decimal = Decimal("0")
    defect_deduction: Decimal = Decimal("0")
    rush_fee: Decimal = Decimal("0")
    tax_amount: Decimal = Decimal("0")
    line_total: Decimal = Decimal("0")


class ReconciliationCreate(BaseModel):
    """手工创建对账单。"""

    vendor_id: int
    project_id: Optional[int] = None
    period_start: date
    period_end: date
    process_fee: Decimal = Decimal("0")
    defect_deduction: Decimal = Decimal("0")
    rush_fee: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("13")
    remark: Optional[str] = None


class ReconciliationGenerate(BaseModel):
    """按供应商/项目与账期生成对账单。"""

    vendor_id: Optional[int] = None
    project_id: Optional[int] = None
    period_start: date
    period_end: date
    rush_fee: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("13")
    remark: Optional[str] = None


class ReconciliationResponse(BaseModel):
    """对账单响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    statement_no: str
    vendor_id: int
    project_id: Optional[int] = None
    period_start: date
    period_end: date
    process_fee: Decimal = Decimal("0")
    defect_deduction: Decimal = Decimal("0")
    rush_fee: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("13")
    tax_amount: Decimal = Decimal("0")
    total_amount: Decimal = Decimal("0")
    status: str
    locked_at: Optional[datetime] = None
    confirmed_by: Optional[int] = None
    confirmed_at: Optional[datetime] = None
    remark: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    items: List[ReconciliationItemResponse] = Field(default_factory=list)
