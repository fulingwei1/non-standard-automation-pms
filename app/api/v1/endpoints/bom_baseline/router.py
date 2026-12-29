# -*- coding: utf-8 -*-
"""BOM 基线冻结、Diff、作废与引用校验路由。"""

from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.bom_baseline import (
    BomBaselineDiffResponse,
    BomBaselineFreezeRequest,
    BomBaselineResponse,
    BomBaselineValidateRequest,
    BomBaselineValidateResponse,
    BomBaselineVoidRequest,
)
from app.services.bom_baseline.service import BomBaselineError, BomBaselineService

router = APIRouter(
    prefix="/bom-baselines",
    tags=["bom-baseline"],
    dependencies=[Depends(deps.require_module("bom-material"))],
)


def _svc(db: Session, user: User) -> BomBaselineService:
    tenant_id = user.tenant_id
    if tenant_id is None:
        raise BomBaselineError(
            "TENANT_REQUIRED", "当前用户缺少租户上下文", 403
        ).to_http()
    return BomBaselineService(db, tenant_id, user)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except BomBaselineError as exc:
        raise exc.to_http() from exc


@router.post("/freeze", response_model=BomBaselineResponse)
def freeze_baseline(
    body: BomBaselineFreezeRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:approve")),
):
    """冻结发布不可变 BOM 基线（须设计评审门禁通过）。"""
    svc = _svc(db, user)
    baseline = _call(svc.freeze, body)
    return svc._to_dict(baseline)


@router.get("")
def list_baselines(
    keyword: Optional[str] = Query(None, max_length=100),
    project_id: Optional[int] = Query(None),
    machine_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:read")),
):
    """BOM 基线版本列表。"""
    svc = _svc(db, user)
    result = _call(
        svc.list_baselines,
        keyword=keyword,
        project_id=project_id,
        machine_id=machine_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
        include_items=False,
    )
    return pagination.to_response(result["items"], result["total"])


@router.get("/diff", response_model=BomBaselineDiffResponse)
def diff_baselines(
    from_id: int = Query(..., description="源基线ID"),
    to_id: int = Query(..., description="目标基线ID"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:read")),
):
    """任意两个基线版本逐项 Diff。"""
    svc = _svc(db, user)
    return _call(svc.diff, from_id, to_id)


@router.post("/validate", response_model=BomBaselineValidateResponse)
def validate_baseline(
    body: BomBaselineValidateRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:read")),
):
    """采购/生产引用基线有效性校验（明确错误码）。"""
    svc = _svc(db, user)
    return _call(svc.validate, body)


@router.get("/{baseline_id}", response_model=BomBaselineResponse)
def get_baseline(
    baseline_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:read")),
):
    svc = _svc(db, user)
    baseline = _call(svc.get, baseline_id)
    return svc._to_dict(baseline)


@router.post("/{baseline_id}/void", response_model=BomBaselineResponse)
def void_baseline(
    body: BomBaselineVoidRequest,
    baseline_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("bom:approve")),
):
    """作废基线（明细仍不可变）。"""
    svc = _svc(db, user)
    baseline = _call(svc.void, baseline_id, body)
    return svc._to_dict(baseline)
