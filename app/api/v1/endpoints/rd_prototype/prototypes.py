# -*- coding: utf-8 -*-
"""研发样机台账 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.rd_prototype import (
    RdPrototypeCreate,
    RdPrototypeMovementCreate,
    RdPrototypeMovementResponse,
    RdPrototypeResponse,
    RdPrototypeStatusChange,
    RdPrototypeUpdate,
)
from app.services.rd_prototype import RdPrototypeService

from .export_helpers import csv_response, excel_response

router = APIRouter()


@router.get("/prototypes/export/csv")
def export_prototypes_csv(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出样机台账 CSV。"""
    service = RdPrototypeService(db)
    rows, _ = service.list_prototypes(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=0,
        limit=10000,
    )
    header = [
        "样机编号",
        "名称",
        "规格型号",
        "来源",
        "研发项目ID",
        "归集成本",
        "状态",
        "保管人",
        "存放位置",
        "入库日期",
    ]
    data = [
        [
            r.prototype_no,
            r.name,
            r.spec_model or "",
            r.source,
            r.rd_project_id or "",
            str(r.material_cost or 0),
            r.status,
            r.custodian_name or "",
            r.storage_location or "",
            str(r.inbound_date or ""),
        ]
        for r in rows
    ]
    return csv_response("rd_prototypes", [header, *data])


@router.get("/prototypes/export/excel")
def export_prototypes_excel(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出样机台账 Excel。"""
    service = RdPrototypeService(db)
    rows, _ = service.list_prototypes(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=0,
        limit=10000,
    )
    columns = [
        {"key": "prototype_no", "label": "样机编号"},
        {"key": "name", "label": "名称"},
        {"key": "spec_model", "label": "规格型号"},
        {"key": "source", "label": "来源"},
        {"key": "rd_project_id", "label": "研发项目ID"},
        {"key": "material_cost", "label": "归集成本"},
        {"key": "status", "label": "状态"},
        {"key": "custodian_name", "label": "保管人"},
        {"key": "storage_location", "label": "存放位置"},
        {"key": "inbound_date", "label": "入库日期"},
    ]
    data = [
        {
            "prototype_no": r.prototype_no,
            "name": r.name,
            "spec_model": r.spec_model,
            "source": r.source,
            "rd_project_id": r.rd_project_id,
            "material_cost": float(r.material_cost or 0),
            "status": r.status,
            "custodian_name": r.custodian_name,
            "storage_location": r.storage_location,
            "inbound_date": str(r.inbound_date or ""),
        }
        for r in rows
    ]
    return excel_response("rd_prototypes", data, columns, "研发样机台账")


@router.get("/prototypes", response_model=dict)
def list_prototypes(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:read")),
):
    """分页查询样机台账。"""
    service = RdPrototypeService(db)
    rows, total = service.list_prototypes(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    items = [RdPrototypeResponse.model_validate(row) for row in rows]
    return pagination.to_response(items, total)


@router.post("/prototypes", response_model=RdPrototypeResponse, status_code=201)
def create_prototype(
    body: RdPrototypeCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:write")),
):
    """新建样机台账。"""
    service = RdPrototypeService(db)
    item = service.create_prototype(body.model_dump(), current_user)
    return RdPrototypeResponse.model_validate(item)


@router.get("/prototypes/{prototype_id}", response_model=RdPrototypeResponse)
def get_prototype(
    prototype_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:read")),
):
    """样机详情（含状态审计与去向记录）。"""
    service = RdPrototypeService(db)
    item = service.get_prototype(prototype_id, current_user)
    return RdPrototypeResponse.model_validate(item)


@router.put("/prototypes/{prototype_id}", response_model=RdPrototypeResponse)
def update_prototype(
    prototype_id: int,
    body: RdPrototypeUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:write")),
):
    """更新样机基础信息。"""
    service = RdPrototypeService(db)
    item = service.update_prototype(
        prototype_id, body.model_dump(exclude_unset=True), current_user
    )
    return RdPrototypeResponse.model_validate(item)


@router.post(
    "/prototypes/{prototype_id}/status",
    response_model=RdPrototypeResponse,
)
def change_prototype_status(
    prototype_id: int,
    body: RdPrototypeStatusChange,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:write")),
):
    """样机状态流转（写审计日志）。"""
    service = RdPrototypeService(db)
    item = service.change_status(prototype_id, body.model_dump(), current_user)
    return RdPrototypeResponse.model_validate(item)


@router.post(
    "/prototypes/{prototype_id}/movements",
    response_model=RdPrototypeMovementResponse,
    status_code=201,
)
def add_prototype_movement(
    prototype_id: int,
    body: RdPrototypeMovementCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:write")),
):
    """登记入库/位置/保管人变更。"""
    service = RdPrototypeService(db)
    movement = service.add_movement(prototype_id, body.model_dump(), current_user)
    return RdPrototypeMovementResponse.model_validate(movement)
