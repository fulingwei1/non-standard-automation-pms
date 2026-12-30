# -*- coding: utf-8 -*-
"""IPO 存货账实核查 API。"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.ipo_inventory_compliance import (
    SnapshotRunRequest,
    StocktakeVarianceCreate,
    StocktakeVarianceUpdate,
)
from app.services.ipo_inventory_compliance import IpoInventoryComplianceService

router = APIRouter(
    prefix="/finance/inventory-compliance",
    tags=["IPO存货账实核查"],
)


def _tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(400, "当前用户缺少租户上下文")
    return int(user.tenant_id)


def _svc(db: Session, user: User) -> IpoInventoryComplianceService:
    return IpoInventoryComplianceService(db, _tenant_id(user))


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/summary")
def get_summary(
    as_of_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    """顶部 KPI 汇总。"""
    from datetime import date as date_cls

    as_of = date_cls.fromisoformat(as_of_date) if as_of_date else None
    svc = _svc(db, current_user)
    return _call(svc.get_summary, as_of_date=as_of)


@router.post("/snapshots/run")
def run_snapshot(
    body: SnapshotRunRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:write")
    ),
):
    """执行存货合规扫描并生成快照。"""
    svc = _svc(db, current_user)
    snap = _call(
        svc.run_snapshot,
        as_of_date=body.as_of_date,
        created_by=current_user.id,
        notes=body.notes,
    )
    return svc.serialize_snapshot(snap)


@router.get("/snapshots")
def list_snapshots(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    svc = _svc(db, current_user)
    items, total = svc.list_snapshots(
        offset=pagination.offset, limit=pagination.limit
    )
    return {
        "items": [svc.serialize_snapshot(x) for x in items],
        "total": total,
        "page": pagination.page,
        "page_size": pagination.page_size,
    }


@router.get("/snapshots/{snapshot_id}")
def get_snapshot(
    snapshot_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    svc = _svc(db, current_user)
    snap = _call(svc.get_snapshot, snapshot_id)
    return svc.serialize_snapshot(snap)


@router.get("/shipped-goods")
def list_shipped_goods(
    snapshot_id: Optional[int] = None,
    red_only: bool = False,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    """发出商品超期未验收明细 + 库龄分段汇总。"""
    svc = _svc(db, current_user)
    return svc.list_shipped_goods(
        snapshot_id=snapshot_id,
        red_only=red_only,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.get("/stale-aging")
def list_stale_aging(
    snapshot_id: Optional[int] = None,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    """在途/呆滞库龄清单。"""
    svc = _svc(db, current_user)
    return svc.list_stale_aging(
        snapshot_id=snapshot_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.get("/consumption-alerts")
def list_consumption_alerts(
    snapshot_id: Optional[int] = None,
    category: Optional[str] = Query(
        None,
        description="OVER_BOM/ORPHAN_ISSUE/POST_CLOSE_ISSUE/CROSS_PROJECT",
    ),
    red_only: bool = True,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    """项目异常耗用四类红灯。"""
    svc = _svc(db, current_user)
    return svc.list_consumption_alerts(
        snapshot_id=snapshot_id,
        category=category,
        red_only=red_only,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.get("/stocktake-variances")
def list_stocktake_variances(
    status: Optional[str] = None,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    svc = _svc(db, current_user)
    items, total = svc.list_stocktake_variances(
        status=status, offset=pagination.offset, limit=pagination.limit
    )
    return {
        "items": [svc.serialize_variance(x) for x in items],
        "total": total,
        "page": pagination.page,
        "page_size": pagination.page_size,
    }


@router.post("/stocktake-variances")
def create_stocktake_variance(
    body: StocktakeVarianceCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:write")
    ),
):
    svc = _svc(db, current_user)
    row = _call(
        svc.create_stocktake_variance,
        body.model_dump(),
        created_by=current_user.id,
    )
    return svc.serialize_variance(row)


@router.patch("/stocktake-variances/{variance_id}")
def update_stocktake_variance(
    variance_id: int,
    body: StocktakeVarianceUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:write")
    ),
):
    svc = _svc(db, current_user)
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    row = _call(svc.update_stocktake_variance, variance_id, data)
    return svc.serialize_variance(row)


@router.get("/export")
def export_workpaper(
    snapshot_id: Optional[int] = None,
    fmt: str = Query("csv", pattern="^(csv|json)$"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:inventory_compliance:read")
    ),
):
    """一键导出 IPO 存货核查 CSV/JSON 底稿。"""
    svc = _svc(db, current_user)
    content, media_type, filename = _call(
        svc.export_workpaper, snapshot_id=snapshot_id, fmt=fmt
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
