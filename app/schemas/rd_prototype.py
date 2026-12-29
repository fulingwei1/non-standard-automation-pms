# -*- coding: utf-8 -*-
"""研发样机与报废处置台账 Schema。"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class RdPrototypeCreate(BaseModel):
    """创建样机"""

    name: str = Field(max_length=200, description="样机名称")
    spec_model: Optional[str] = Field(None, max_length=200, description="规格型号")
    source: str = Field(default="SELF_MADE", description="来源")
    rd_project_id: Optional[int] = Field(None, description="关联研发项目ID")
    material_cost: Decimal = Field(default=Decimal("0"), description="物料归集成本")
    custodian_id: Optional[int] = None
    custodian_name: Optional[str] = Field(None, max_length=50)
    storage_location: Optional[str] = Field(None, max_length=200)
    inbound_date: Optional[date] = None
    remark: Optional[str] = None


class RdPrototypeUpdate(BaseModel):
    """更新样机基础信息"""

    name: Optional[str] = Field(None, max_length=200)
    spec_model: Optional[str] = Field(None, max_length=200)
    source: Optional[str] = None
    rd_project_id: Optional[int] = None
    material_cost: Optional[Decimal] = None
    custodian_id: Optional[int] = None
    custodian_name: Optional[str] = Field(None, max_length=50)
    storage_location: Optional[str] = Field(None, max_length=200)
    inbound_date: Optional[date] = None
    remark: Optional[str] = None


class RdPrototypeStatusChange(BaseModel):
    """样机状态变更"""

    to_status: str = Field(description="目标状态")
    approval_ref: Optional[str] = Field(None, max_length=100, description="审批/依据编号")
    basis_note: Optional[str] = Field(None, description="审批/依据说明")


class RdPrototypeMovementCreate(BaseModel):
    """登记入库/去向变更"""

    movement_type: str = Field(description="变更类型")
    to_location: Optional[str] = Field(None, max_length=200)
    to_custodian: Optional[str] = Field(None, max_length=50)
    note: Optional[str] = None


class RdPrototypeStatusLogResponse(BaseModel):
    """状态审计日志响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    prototype_id: int
    from_status: Optional[str] = None
    to_status: str
    changed_by: int
    changed_at: datetime
    approval_ref: Optional[str] = None
    basis_note: Optional[str] = None


class RdPrototypeMovementResponse(BaseModel):
    """去向变更响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    prototype_id: int
    movement_type: str
    from_location: Optional[str] = None
    to_location: Optional[str] = None
    from_custodian: Optional[str] = None
    to_custodian: Optional[str] = None
    note: Optional[str] = None
    recorded_by: int
    recorded_at: datetime


class RdPrototypeResponse(BaseModel):
    """样机响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    prototype_no: str
    name: str
    spec_model: Optional[str] = None
    source: str
    rd_project_id: Optional[int] = None
    material_cost: Decimal
    status: str
    custodian_id: Optional[int] = None
    custodian_name: Optional[str] = None
    storage_location: Optional[str] = None
    inbound_date: Optional[date] = None
    remark: Optional[str] = None
    is_active: bool = True
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    status_logs: List[RdPrototypeStatusLogResponse] = Field(default_factory=list)
    movements: List[RdPrototypeMovementResponse] = Field(default_factory=list)


class RdScrapDisposalCreate(BaseModel):
    """创建报废单"""

    rd_project_id: Optional[int] = None
    prototype_id: Optional[int] = None
    scrap_reason: str = Field(description="报废原因")
    technical_conclusion: Optional[str] = None
    book_cost: Decimal = Field(default=Decimal("0"))
    residual_value_assessed: Decimal = Field(default=Decimal("0"))
    disposal_method: Optional[str] = None
    remark: Optional[str] = None


class RdScrapDisposalUpdate(BaseModel):
    """更新报废单（仅草稿）"""

    rd_project_id: Optional[int] = None
    prototype_id: Optional[int] = None
    scrap_reason: Optional[str] = None
    technical_conclusion: Optional[str] = None
    book_cost: Optional[Decimal] = None
    residual_value_assessed: Optional[Decimal] = None
    disposal_method: Optional[str] = None
    remark: Optional[str] = None


class RdScrapApproveRequest(BaseModel):
    """审批报废单"""

    approved: bool = Field(description="是否通过")
    approval_remark: Optional[str] = None


class RdScrapDisposeRequest(BaseModel):
    """执行处置闭环"""

    disposal_method: str = Field(description="处置方式")
    residual_received_amount: Decimal = Field(default=Decimal("0"))
    voucher_no: Optional[str] = Field(None, max_length=100)
    attachment_refs: Optional[str] = None
    remark: Optional[str] = None


class RdScrapDisposalResponse(BaseModel):
    """报废单响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    scrap_no: str
    rd_project_id: Optional[int] = None
    prototype_id: Optional[int] = None
    scrap_reason: str
    technical_conclusion: Optional[str] = None
    book_cost: Decimal
    residual_value_assessed: Decimal
    disposal_method: Optional[str] = None
    residual_received_amount: Decimal
    voucher_no: Optional[str] = None
    attachment_refs: Optional[str] = None
    status: str
    submitted_by: Optional[int] = None
    submitted_at: Optional[datetime] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    approval_remark: Optional[str] = None
    disposed_by: Optional[int] = None
    disposed_at: Optional[datetime] = None
    remark: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RdPrototypeSummaryItem(BaseModel):
    """汇总视图单项"""

    rd_project_id: Optional[int] = None
    rd_project_no: Optional[str] = None
    rd_project_name: Optional[str] = None
    prototype_count: int = 0
    total_material_cost: Decimal = Decimal("0")
    status_breakdown: dict = Field(default_factory=dict)
    scrap_total_book_cost: Decimal = Decimal("0")
    scrap_residual_received: Decimal = Decimal("0")
    residual_recovery_rate: Optional[float] = None
