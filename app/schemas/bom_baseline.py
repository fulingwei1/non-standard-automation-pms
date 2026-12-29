# -*- coding: utf-8 -*-
"""BOM 发布基线 Schema。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class BomBaselineFreezeRequest(BaseModel):
    """冻结 BOM 发布基线。"""

    bom_id: int = Field(..., description="来源 BOM ID")
    design_review_id: int = Field(..., description="已通过的设计评审门禁单ID")
    remark: Optional[str] = None


class BomBaselineVoidRequest(BaseModel):
    """作废基线。"""

    reason: str = Field(..., min_length=1, max_length=500)


class BomBaselineValidateRequest(BaseModel):
    """采购/生产引用基线有效性校验。"""

    baseline_id: Optional[int] = None
    bom_id: Optional[int] = None
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    require_active: bool = Field(True, description="是否要求 ACTIVE 状态")


class BomBaselineItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_no: int
    material_id: Optional[int] = None
    material_code: str
    material_name: str
    specification: Optional[str] = None
    brand: Optional[str] = None
    drawing_no: Optional[str] = None
    unit: Optional[str] = None
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    source_type: Optional[str] = None
    level: Optional[int] = None
    sort_order: Optional[int] = None
    remark: Optional[str] = None


class BomBaselineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    baseline_no: str
    version: str
    project_id: int
    machine_id: Optional[int] = None
    bom_id: int
    design_review_id: int
    status: str
    bom_no: str
    bom_name: str
    bom_version: Optional[str] = None
    total_items: int
    total_amount: Decimal
    frozen_by: int
    frozen_at: datetime
    voided_by: Optional[int] = None
    voided_at: Optional[datetime] = None
    void_reason: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    items: List[BomBaselineItemResponse] = []


class BomBaselineDiffItem(BaseModel):
    """单行 Diff。"""

    change_type: str = Field(..., description="ADDED/REMOVED/QTY_CHANGED/SPEC_CHANGED")
    material_code: str
    material_name: str
    from_item: Optional[BomBaselineItemResponse] = None
    to_item: Optional[BomBaselineItemResponse] = None
    qty_delta: Optional[Decimal] = None
    amount_delta: Optional[Decimal] = None
    spec_changed: bool = False
    brand_changed: bool = False


class BomBaselineDiffResponse(BaseModel):
    """两基线版本 Diff 结果。"""

    from_baseline_id: int
    to_baseline_id: int
    from_version: str
    to_version: str
    added_count: int = 0
    removed_count: int = 0
    qty_changed_count: int = 0
    spec_changed_count: int = 0
    amount_delta: Decimal = Decimal("0")
    items: List[BomBaselineDiffItem] = []


class BomBaselineValidateResponse(BaseModel):
    """基线有效性校验结果。"""

    valid: bool
    error_code: Optional[str] = None
    message: str
    baseline_id: Optional[int] = None
    baseline_version: Optional[str] = None
    baseline_status: Optional[str] = None
