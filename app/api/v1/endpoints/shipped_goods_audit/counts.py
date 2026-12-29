# -*- coding: utf-8 -*-
"""存货盘点与差异审批路由。"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.endpoints.shipped_goods_audit.common import (
    ApproveUser,
    Database,
    ReadUser,
    WriteUser,
    call,
    tenant_id,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.shipped_goods_audit import (
    SgaStockCountLine,
    SgaStockCountTask,
    SgaStockCountVariance,
)
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.shipped_goods_audit import (
    StockCountLineCreate,
    StockCountLineResponse,
    StockCountTaskCreate,
    StockCountTaskResponse,
    StockCountVarianceResponse,
    VarianceActionRequest,
)
from app.services.shipped_goods_audit import stock_count

router = APIRouter()


@router.get("/count-tasks", response_model=ResponseModel)
def list_count_tasks(
    keyword: Optional[str] = Query(None),
    count_type: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = db.query(SgaStockCountTask)
    query = apply_keyword_filter(
        query, SgaStockCountTask, keyword, ["task_no", "title", "warehouse_name"]
    )
    if count_type:
        query = query.filter(SgaStockCountTask.count_type == count_type.upper())
    total = query.count()
    rows = apply_pagination(
        query.order_by(SgaStockCountTask.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    items = []
    for row in rows:
        data = StockCountTaskResponse.model_validate(row).model_dump()
        data["line_count"] = (
            db.query(SgaStockCountLine).filter(SgaStockCountLine.task_id == row.id).count()
        )
        data["total_diff_amount"] = stock_count.task_diff_total(db, row.id)
        items.append(data)
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        },
    )


@router.post("/count-tasks", response_model=ResponseModel[StockCountTaskResponse])
def create_count_task(
    payload: StockCountTaskCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(
        stock_count.create_task, db, tenant_id(current_user), current_user.id, payload
    )
    data = StockCountTaskResponse.model_validate(row).model_dump()
    data["line_count"] = (
        db.query(SgaStockCountLine).filter(SgaStockCountLine.task_id == row.id).count()
    )
    data["total_diff_amount"] = stock_count.task_diff_total(db, row.id)
    return ResponseModel(code=200, message="created", data=data)


@router.get(
    "/count-tasks/{task_id}/lines",
    response_model=ResponseModel[List[StockCountLineResponse]],
)
def list_count_lines(
    task_id: int,
    db: Session = Database,
    current_user: User = ReadUser,
):
    task = stock_count.get_task(db, task_id)
    if not task:
        raise HTTPException(404, "盘点任务不存在")
    rows = (
        db.query(SgaStockCountLine)
        .filter(SgaStockCountLine.task_id == task_id)
        .order_by(SgaStockCountLine.id.asc())
        .all()
    )
    return ResponseModel(
        code=200,
        message="ok",
        data=[StockCountLineResponse.model_validate(r) for r in rows],
    )


@router.post(
    "/count-tasks/{task_id}/lines",
    response_model=ResponseModel[List[StockCountLineResponse]],
)
def add_count_lines(
    task_id: int,
    lines: List[StockCountLineCreate],
    db: Session = Database,
    current_user: User = WriteUser,
):
    task = stock_count.get_task(db, task_id)
    if not task:
        raise HTTPException(404, "盘点任务不存在")
    rows = call(stock_count.add_lines, db, task, lines)
    return ResponseModel(
        code=200,
        message="added",
        data=[StockCountLineResponse.model_validate(r) for r in rows],
    )


@router.post(
    "/count-tasks/{task_id}/submit-variance",
    response_model=ResponseModel[StockCountVarianceResponse],
)
def submit_variance(
    task_id: int,
    db: Session = Database,
    current_user: User = WriteUser,
):
    task = stock_count.get_task(db, task_id)
    if not task:
        raise HTTPException(404, "盘点任务不存在")
    row = call(stock_count.submit_variance, db, task, current_user.id)
    return ResponseModel(
        code=200,
        message="submitted",
        data=StockCountVarianceResponse.model_validate(row),
    )


@router.get("/variances", response_model=ResponseModel)
def list_variances(
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = db.query(SgaStockCountVariance)
    if status:
        query = query.filter(SgaStockCountVariance.status == status)
    total = query.count()
    rows = apply_pagination(
        query.order_by(SgaStockCountVariance.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [StockCountVarianceResponse.model_validate(r) for r in rows],
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        },
    )


@router.post(
    "/variances/{variance_id}/warehouse-approve",
    response_model=ResponseModel[StockCountVarianceResponse],
)
def warehouse_approve(
    variance_id: int,
    payload: VarianceActionRequest = VarianceActionRequest(),
    db: Session = Database,
    current_user: User = ApproveUser,
):
    variance = stock_count.get_variance(db, variance_id)
    if not variance:
        raise HTTPException(404, "差异单不存在")
    row = call(stock_count.warehouse_approve, db, variance, current_user.id, payload)
    return ResponseModel(
        code=200,
        message="warehouse_approved",
        data=StockCountVarianceResponse.model_validate(row),
    )


@router.post(
    "/variances/{variance_id}/finance-approve",
    response_model=ResponseModel[StockCountVarianceResponse],
)
def finance_approve(
    variance_id: int,
    payload: VarianceActionRequest = VarianceActionRequest(),
    db: Session = Database,
    current_user: User = ApproveUser,
):
    variance = stock_count.get_variance(db, variance_id)
    if not variance:
        raise HTTPException(404, "差异单不存在")
    row = call(stock_count.finance_approve, db, variance, current_user.id, payload)
    return ResponseModel(
        code=200,
        message="finance_approved",
        data=StockCountVarianceResponse.model_validate(row),
    )


@router.post(
    "/variances/{variance_id}/reject",
    response_model=ResponseModel[StockCountVarianceResponse],
)
def reject_variance(
    variance_id: int,
    payload: VarianceActionRequest,
    db: Session = Database,
    current_user: User = ApproveUser,
):
    variance = stock_count.get_variance(db, variance_id)
    if not variance:
        raise HTTPException(404, "差异单不存在")
    row = call(stock_count.reject_variance, db, variance, current_user.id, payload)
    return ResponseModel(
        code=200,
        message="rejected",
        data=StockCountVarianceResponse.model_validate(row),
    )


@router.get("/variances/{variance_id}/logs", response_model=ResponseModel)
def variance_logs(
    variance_id: int,
    db: Session = Database,
    current_user: User = ReadUser,
):
    variance = stock_count.get_variance(db, variance_id)
    if not variance:
        raise HTTPException(404, "差异单不存在")
    logs = stock_count.list_approval_logs(db, variance_id)
    return ResponseModel(
        code=200,
        message="ok",
        data=[
            {
                "id": log.id,
                "variance_id": log.variance_id,
                "actor_id": log.actor_id,
                "action": log.action,
                "from_status": log.from_status,
                "to_status": log.to_status,
                "note": log.note,
                "created_at": log.created_at,
            }
            for log in logs
        ],
    )
