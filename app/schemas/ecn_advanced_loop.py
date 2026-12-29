# -*- coding: utf-8 -*-
"""ECN 进阶闭环 Schema：供应商签收 / 横展 / 核销 / 复盘看板。"""

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class SupplierNoticeCreate(BaseModel):
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    purchase_order_id: Optional[int] = None
    purchase_order_no: Optional[str] = None
    outsourcing_order_id: Optional[int] = None
    outsourcing_order_no: Optional[str] = None
    material_id: Optional[int] = None
    material_code: Optional[str] = None
    material_name: Optional[str] = None
    old_drawing_version: Optional[str] = None
    new_drawing_version: Optional[str] = None
    drawing_no: Optional[str] = None
    remark: Optional[str] = None
    auto_send: bool = False
    ack_days: int = 3


class SupplierNoticeAck(BaseModel):
    acknowledged_by_name: str = Field(..., min_length=1)
    ack_remark: Optional[str] = None
    stop_old_effective_at: Optional[datetime] = None
    start_new_effective_at: Optional[datetime] = None


class SupplierNoticeSend(BaseModel):
    ack_days: int = 3


class HorizontalExpandMark(BaseModel):
    is_common_defect: bool = True
    platform_module_code: Optional[str] = None


class HorizontalExpandSearch(BaseModel):
    material_code: Optional[str] = None
    module_code: Optional[str] = None


class HorizontalExpandBatchCreate(BaseModel):
    project_ids: List[int] = Field(..., min_length=1)
    include_delivered: bool = True


class ChecklistItemUpdate(BaseModel):
    is_checked: Optional[bool] = None
    status: Optional[str] = None
    executor_id: Optional[int] = None
    executor_name: Optional[str] = None
    completed_at: Optional[datetime] = None
    evidence_note: Optional[str] = None
    evidence_refs: Optional[List[Any]] = None
    remark: Optional[str] = None
