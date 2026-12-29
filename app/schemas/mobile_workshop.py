# -*- coding: utf-8 -*-
"""车间移动端 Schema"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ScanResolveRequest(BaseModel):
    """扫码解析请求"""

    raw: str = Field(..., min_length=1, description="扫码原始内容")


class ScanResolveResponse(BaseModel):
    """扫码解析响应"""

    scan_type: str = Field(description="WO/WS/MAT/UNKNOWN")
    code: str = Field(description="解析出的业务编码")
    entity_id: Optional[int] = None
    entity: Optional[Dict[str, Any]] = None
    navigate_to: Optional[str] = Field(
        default=None, description="建议前端跳转路径"
    )
    message: Optional[str] = None


class QRContentResponse(BaseModel):
    """二维码内容生成响应"""

    entity_type: str
    entity_id: int
    code: str
    qr_content: str
    payload: Dict[str, Any]


class ShortageExpediteRequest(BaseModel):
    """一键缺料上报并催采购"""

    project_id: int
    material_id: int
    shortage_qty: Decimal = Field(gt=0)
    required_qty: Optional[Decimal] = Field(default=None, gt=0)
    work_order_id: Optional[int] = None
    machine_id: Optional[int] = None
    urgent_level: str = Field(default="URGENT")
    expected_arrival_date: Optional[date] = None
    report_location: Optional[str] = None
    remark: Optional[str] = None
    purchase_order_id: Optional[int] = None


class ShortageExpediteResponse(BaseModel):
    """催料响应"""

    shortage_report_id: int
    shortage_report_no: str
    expedite_request_id: int
    expedite_request_no: str
    expedite_record_id: Optional[int] = None
    status: str
    notify_status: str
    material_code: str
    material_name: str
    shortage_qty: Decimal
    expected_arrival_date: Optional[date] = None
    purchase_order_id: Optional[int] = None
    purchase_order_no: Optional[str] = None
    purchaser_id: Optional[int] = None
    purchaser_name: Optional[str] = None
    work_order_id: Optional[int] = None
    project_id: int


class ExpediteProgressItem(BaseModel):
    """催料进度项"""

    id: int
    request_no: str
    shortage_report_id: int
    shortage_report_no: Optional[str] = None
    material_code: str
    material_name: str
    shortage_qty: Decimal
    expected_arrival_date: Optional[date] = None
    purchase_order_no: Optional[str] = None
    purchaser_name: Optional[str] = None
    status: str
    notify_status: str
    work_order_id: Optional[int] = None
    project_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ExceptionPhotoResponse(BaseModel):
    """异常照片响应"""

    id: int
    exception_id: Optional[int] = None
    original_filename: str
    content_type: str
    file_size: int
    relative_path: str
    download_url: str
    uploaded_by: int
    uploaded_at: datetime
    tenant_id: Optional[int] = None


class ExceptionPhotoListResponse(BaseModel):
    """照片列表"""

    items: List[ExceptionPhotoResponse]
    total: int
