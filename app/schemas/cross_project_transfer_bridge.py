# -*- coding: utf-8 -*-
"""跨项目调拨桥接 Pydantic 模式。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _positive_qty(v: Decimal) -> Decimal:
    q = Decimal(str(v))
    if q <= 0:
        raise ValueError("数量必须大于 0")
    return q.quantize(Decimal("0.0001"))


class HoldingSeedRequest(BaseModel):
    """登记/补录项目已领物料余额（测试与存量对齐）。"""

    project_id: int
    material_id: int
    quantity: Decimal
    unit_price: Decimal = Decimal("0")
    batch_number: str = ""
    location: str = ""
    reserved_qty: Decimal = Decimal("0")
    isolation_flag: str = "NORMAL"

    @field_validator("quantity")
    @classmethod
    def validate_qty(cls, v: Decimal) -> Decimal:
        return _positive_qty(v)


class HoldingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    material_id: int
    material_code: str
    material_name: str
    batch_number: str
    location: str
    issued_qty: Decimal
    reserved_qty: Decimal
    unit_price: Decimal
    isolation_flag: str


class ImpactPreviewRequest(BaseModel):
    from_project_id: int
    material_id: int
    quantity: Decimal
    batch_number: str = ""
    from_location: str = ""

    @field_validator("quantity")
    @classmethod
    def validate_qty(cls, v: Decimal) -> Decimal:
        return _positive_qty(v)


class ImpactPreviewResponse(BaseModel):
    level: str
    message: str
    available_qty: Decimal
    reserved_qty: Decimal
    remaining_after: Decimal
    open_shortage: bool = False


class TransferCreateRequest(BaseModel):
    from_project_id: int
    to_project_id: int
    material_id: int
    quantity: Decimal
    unit_price: Optional[Decimal] = None
    batch_number: str = ""
    from_location: Optional[str] = None
    to_location: Optional[str] = None
    transfer_reason: str = Field(..., min_length=1, max_length=2000)
    require_return: bool = False
    idempotency_key: Optional[str] = Field(None, max_length=64)
    remark: Optional[str] = None

    @field_validator("quantity")
    @classmethod
    def validate_qty(cls, v: Decimal) -> Decimal:
        return _positive_qty(v)


class TransferApproveRequest(BaseModel):
    approved: bool = True
    approval_note: Optional[str] = None
    request_id: Optional[str] = Field(None, max_length=64)


class TransferExecuteRequest(BaseModel):
    request_id: Optional[str] = Field(None, max_length=64)
    remark: Optional[str] = None


class TransferResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transfer_no: str
    idempotency_key: str
    from_project_id: int
    to_project_id: int
    from_project_name: Optional[str] = None
    to_project_name: Optional[str] = None
    material_id: int
    material_code: str
    material_name: str
    batch_number: str
    from_location: str
    to_location: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    transfer_reason: str
    require_return: bool
    status: str
    impact_level: Optional[str] = None
    impact_message: Optional[str] = None
    source_cost_id: Optional[int] = None
    target_cost_id: Optional[int] = None
    out_tx_id: Optional[int] = None
    in_tx_id: Optional[int] = None
    created_by: int
    created_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    remark: Optional[str] = None


class ReturnCreateRequest(BaseModel):
    project_id: int
    material_id: int
    quantity: Decimal
    unit_price: Optional[Decimal] = None
    batch_number: str = ""
    from_location: Optional[str] = None
    to_location: str = "公共仓"
    return_type: str = "GOOD"
    idempotency_key: Optional[str] = Field(None, max_length=64)
    remark: Optional[str] = None

    @field_validator("quantity")
    @classmethod
    def validate_qty(cls, v: Decimal) -> Decimal:
        return _positive_qty(v)

    @field_validator("return_type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        value = (v or "GOOD").upper()
        if value not in {"GOOD", "DEFECTIVE", "STAGNANT"}:
            raise ValueError("return_type 须为 GOOD/DEFECTIVE/STAGNANT")
        return value


class ReturnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    return_no: str
    idempotency_key: str
    project_id: int
    project_name: Optional[str] = None
    material_id: int
    material_code: str
    material_name: str
    batch_number: str
    from_location: str
    to_location: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    return_type: str
    status: str
    cost_id: Optional[int] = None
    tx_id: Optional[int] = None
    created_by: int
    created_at: Optional[datetime] = None
    remark: Optional[str] = None


class CostPairResponse(BaseModel):
    transfer_id: int
    transfer_no: str
    from_project_id: int
    to_project_id: int
    material_code: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    source_cost_id: Optional[int] = None
    source_cost_amount: Optional[Decimal] = None
    target_cost_id: Optional[int] = None
    target_cost_amount: Optional[Decimal] = None
    status: str


class CostPairListResponse(BaseModel):
    items: List[CostPairResponse]
    total: int
