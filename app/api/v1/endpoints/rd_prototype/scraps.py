# -*- coding: utf-8 -*-
"""研发报废处置台账 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.rd_prototype import (
    RdScrapApproveRequest,
    RdScrapDisposalCreate,
    RdScrapDisposalResponse,
    RdScrapDisposalUpdate,
    RdScrapDisposeRequest,
)
from app.services.rd_prototype import RdPrototypeService

from .export_helpers import csv_response, excel_response

router = APIRouter()


@router.get("/scraps/export/csv")
def export_scraps_csv(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出报废台账 CSV。"""
    service = RdPrototypeService(db)
    rows, _ = service.list_scraps(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=0,
        limit=10000,
    )
    header = [
        "报废单号",
        "研发项目ID",
        "样机ID",
        "报废原因",
        "账面成本",
        "残值评估",
        "处置方式",
        "残值回款",
        "凭证号",
        "状态",
    ]
    data = [
        [
            r.scrap_no,
            r.rd_project_id or "",
            r.prototype_id or "",
            r.scrap_reason,
            str(r.book_cost or 0),
            str(r.residual_value_assessed or 0),
            r.disposal_method or "",
            str(r.residual_received_amount or 0),
            r.voucher_no or "",
            r.status,
        ]
        for r in rows
    ]
    return csv_response("rd_scrap_disposals", [header, *data])


@router.get("/scraps/export/excel")
def export_scraps_excel(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出报废台账 Excel。"""
    service = RdPrototypeService(db)
    rows, _ = service.list_scraps(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=0,
        limit=10000,
    )
    columns = [
        {"key": "scrap_no", "label": "报废单号"},
        {"key": "rd_project_id", "label": "研发项目ID"},
        {"key": "prototype_id", "label": "样机ID"},
        {"key": "scrap_reason", "label": "报废原因"},
        {"key": "book_cost", "label": "账面成本"},
        {"key": "residual_value_assessed", "label": "残值评估"},
        {"key": "disposal_method", "label": "处置方式"},
        {"key": "residual_received_amount", "label": "残值回款"},
        {"key": "voucher_no", "label": "凭证号"},
        {"key": "status", "label": "状态"},
    ]
    data = [
        {
            "scrap_no": r.scrap_no,
            "rd_project_id": r.rd_project_id,
            "prototype_id": r.prototype_id,
            "scrap_reason": r.scrap_reason,
            "book_cost": float(r.book_cost or 0),
            "residual_value_assessed": float(r.residual_value_assessed or 0),
            "disposal_method": r.disposal_method,
            "residual_received_amount": float(r.residual_received_amount or 0),
            "voucher_no": r.voucher_no,
            "status": r.status,
        }
        for r in rows
    ]
    return excel_response("rd_scrap_disposals", data, columns, "报废处置台账")


@router.get("/scraps", response_model=dict)
def list_scraps(
    keyword: Optional[str] = Query(None, max_length=80),
    status: Optional[str] = Query(None, max_length=20),
    rd_project_id: Optional[int] = Query(None, gt=0),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:read")),
):
    """分页查询报废处置台账。"""
    service = RdPrototypeService(db)
    rows, total = service.list_scraps(
        current_user,
        keyword=keyword,
        status_filter=status,
        rd_project_id=rd_project_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    items = [RdScrapDisposalResponse.model_validate(row) for row in rows]
    return pagination.to_response(items, total)


@router.post("/scraps", response_model=RdScrapDisposalResponse, status_code=201)
def create_scrap(
    body: RdScrapDisposalCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:scrap")),
):
    """创建报废单（草稿）。"""
    service = RdPrototypeService(db)
    item = service.create_scrap(body.model_dump(), current_user)
    return RdScrapDisposalResponse.model_validate(item)


@router.get("/scraps/{scrap_id}", response_model=RdScrapDisposalResponse)
def get_scrap(
    scrap_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:read")),
):
    """报废单详情。"""
    service = RdPrototypeService(db)
    item = service.get_scrap(scrap_id, current_user)
    return RdScrapDisposalResponse.model_validate(item)


@router.put("/scraps/{scrap_id}", response_model=RdScrapDisposalResponse)
def update_scrap(
    scrap_id: int,
    body: RdScrapDisposalUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:scrap")),
):
    """更新报废单（仅草稿）。"""
    service = RdPrototypeService(db)
    item = service.update_scrap(
        scrap_id, body.model_dump(exclude_unset=True), current_user
    )
    return RdScrapDisposalResponse.model_validate(item)


@router.post("/scraps/{scrap_id}/submit", response_model=RdScrapDisposalResponse)
def submit_scrap(
    scrap_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:scrap")),
):
    """提交报废审批。"""
    service = RdPrototypeService(db)
    item = service.submit_scrap(scrap_id, current_user)
    return RdScrapDisposalResponse.model_validate(item)


@router.post("/scraps/{scrap_id}/approve", response_model=RdScrapDisposalResponse)
def approve_scrap(
    scrap_id: int,
    body: RdScrapApproveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:approve")),
):
    """审批报废单。"""
    service = RdPrototypeService(db)
    item = service.approve_scrap(scrap_id, body.model_dump(), current_user)
    return RdScrapDisposalResponse.model_validate(item)


@router.post("/scraps/{scrap_id}/dispose", response_model=RdScrapDisposalResponse)
def dispose_scrap(
    scrap_id: int,
    body: RdScrapDisposeRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:scrap")),
):
    """执行处置闭环（残值入账）。"""
    service = RdPrototypeService(db)
    item = service.dispose_scrap(scrap_id, body.model_dump(), current_user)
    return RdScrapDisposalResponse.model_validate(item)
