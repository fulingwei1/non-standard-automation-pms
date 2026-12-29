# -*- coding: utf-8 -*-
"""标准模块版本内容与使用实例写入口。"""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.services.standard_module import (
    ModuleContentService,
    ModuleUsageService,
    require_tenant_id,
)

router = APIRouter(prefix="/ai-modules", tags=["AI标准模块库"])


class BomItemIn(BaseModel):
    line_no: int = 1
    parent_line_no: Optional[int] = None
    material_id: Optional[int] = None
    material_code: Optional[str] = None
    quantity: float = 0
    quantity_param: Optional[str] = None
    unit: Optional[str] = None
    cost_category: Optional[str] = None
    is_optional: bool = False


class AvlItemIn(BaseModel):
    material_id: Optional[int] = None
    brand: Optional[str] = None
    supplier_avl_entry_id: Optional[int] = None
    priority: int = 1
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None


class AssetIn(BaseModel):
    asset_type: str = Field(default="DOCUMENT", max_length=40)
    document_id: Optional[int] = None
    external_type: Optional[str] = None
    external_id: Optional[str] = None
    asset_revision: Optional[str] = None
    checksum: Optional[str] = None
    confidentiality: Optional[str] = None


class UsageIn(BaseModel):
    flow_id: Optional[int] = None
    project_id: Optional[int] = None
    machine_id: Optional[int] = None
    station_code: Optional[str] = None
    module_id: Optional[int] = None
    module_version_id: Optional[int] = None
    version_label: Optional[str] = None
    quantity: float = 1
    parameters_json: Optional[Any] = None
    decision: Optional[str] = None
    nonreuse_reason: Optional[str] = None
    candidate_for_library: bool = False
    delta_json: Optional[Any] = None
    snapshot_json: Optional[Any] = None
    risk_ack_json: Optional[Any] = None
    status: Optional[str] = "ACTIVE"


class HistoryItemIn(BaseModel):
    bom_item_id: Optional[int] = None
    baseline_item_id: Optional[int] = None


def _content(db: Session, user: User) -> ModuleContentService:
    return ModuleContentService(db, require_tenant_id(user))


@router.get("/versions/{vid}/bom-items", response_model=ResponseModel, summary="模块版本 BOM")
def list_bom(
    vid: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    rows = _content(db, current_user).list_bom(vid)
    items = [
        {
            "id": r.id,
            "line_no": r.line_no,
            "material_id": r.material_id,
            "material_code": r.material_code,
            "quantity": float(r.quantity or 0),
            "unit": r.unit,
            "is_optional": bool(r.is_optional),
        }
        for r in rows
    ]
    return ResponseModel(code=200, message="ok", data={"items": items})


@router.post("/versions/{vid}/bom-items", response_model=ResponseModel, summary="新增模块 BOM 行")
def add_bom(
    vid: int,
    body: BomItemIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = _content(db, current_user).add_bom_item(vid, body.model_dump())
    return ResponseModel(code=200, message="ok", data={"id": row.id, "line_no": row.line_no})


@router.post("/bom-items/{bid}/avl", response_model=ResponseModel, summary="新增模块 AVL")
def add_avl(
    bid: int,
    body: AvlItemIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = _content(db, current_user).add_avl_item(bid, body.model_dump())
    return ResponseModel(code=200, message="ok", data={"id": row.id, "priority": row.priority})


@router.get("/versions/{vid}/assets", response_model=ResponseModel, summary="模块版本资产引用")
def list_assets(
    vid: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    rows = _content(db, current_user).list_assets(vid)
    items = [
        {
            "id": r.id,
            "asset_type": r.asset_type,
            "document_id": r.document_id,
            "external_type": r.external_type,
            "external_id": r.external_id,
            "asset_revision": r.asset_revision,
        }
        for r in rows
    ]
    return ResponseModel(code=200, message="ok", data={"items": items})


@router.post("/versions/{vid}/assets", response_model=ResponseModel, summary="引用图纸/代码/文档")
def add_asset(
    vid: int,
    body: AssetIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = _content(db, current_user).add_asset(vid, body.model_dump())
    return ResponseModel(code=200, message="ok", data={"id": row.id})


@router.post("/usages", response_model=ResponseModel, summary="登记模块使用实例")
def create_usage(
    body: UsageIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = ModuleUsageService(db, require_tenant_id(current_user)).create_usage(body.model_dump())
    return ResponseModel(code=200, message="ok", data={"id": row.id, "status": row.status})


@router.post(
    "/usages/{uid}/history-items",
    response_model=ResponseModel,
    summary="登记模块用法与历史 BOM 映射",
)
def add_history(
    uid: int,
    body: HistoryItemIn = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = ModuleUsageService(db, require_tenant_id(current_user)).add_history_item(
        uid, bom_item_id=body.bom_item_id, baseline_item_id=body.baseline_item_id
    )
    return ResponseModel(code=200, message="ok", data={"id": row.id})
