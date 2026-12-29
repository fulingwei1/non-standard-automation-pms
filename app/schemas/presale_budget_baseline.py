# -*- coding: utf-8 -*-
"""售前估算快照与立项预算基线 Schema。"""

from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class InitiationItemAdjust(BaseModel):
    cost_category: str = Field(..., max_length=50, description="成本类别")
    budget_amount: Decimal = Field(..., description="立项核定金额")
    description: Optional[str] = Field(None, description="说明")
    remark: Optional[str] = Field(None, description="备注")


class InitiationAdjustRequest(BaseModel):
    items: List[InitiationItemAdjust] = Field(
        ..., min_length=1, description="按成本类别调整明细"
    )


class InitiationLockRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=500, description="锁定说明")


class SnapshotItemOut(BaseModel):
    item_no: int
    cost_category: str
    cost_item: str
    description: Optional[str] = None
    amount: Decimal
    source_kind: Optional[str] = None
    source_quote_id: Optional[int] = None


class SnapshotOut(BaseModel):
    id: int
    snapshot_no: str
    project_id: int
    quote_id: Optional[int] = None
    quote_version_id: Optional[int] = None
    total_amount: Decimal
    status: str
    frozen_at: Optional[str] = None
    frozen_by: Optional[int] = None
    source_digest: Optional[str] = None
    items: List[SnapshotItemOut] = []


class CategoryCompareRow(BaseModel):
    cost_category: str
    cost_item: str
    presale_estimate: Decimal
    initiation_budget: Decimal
    actual_cost: Decimal
    initiation_adjustment: Decimal
    execution_variance: Decimal
