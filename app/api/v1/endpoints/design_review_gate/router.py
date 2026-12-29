# -*- coding: utf-8 -*-
"""设计评审门禁路由：会签队列与门禁状态。"""

from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.design_review_gate import (
    DesignReviewGateCreate,
    DesignReviewGateResponse,
    DesignReviewSignoffRequest,
    GateStatusResponse,
)
from app.services.design_review_gate.service import (
    DesignReviewGateError,
    DesignReviewGateService,
)

router = APIRouter(
    prefix="/design-review-gates",
    tags=["design-review-gate"],
    dependencies=[Depends(deps.require_module("engineering"))],
)


def _svc(db: Session, user: User) -> DesignReviewGateService:
    tenant_id = user.tenant_id
    if tenant_id is None:
        raise DesignReviewGateError(
            "TENANT_REQUIRED", "当前用户缺少租户上下文", 403
        ).to_http()
    return DesignReviewGateService(db, tenant_id, user)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except DesignReviewGateError as exc:
        raise exc.to_http() from exc


@router.post("", response_model=DesignReviewGateResponse)
def create_review(
    body: DesignReviewGateCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:update")),
):
    """创建设计评审门禁单（含机/电/软三方责任人）。"""
    svc = _svc(db, user)
    review = _call(svc.create, body)
    return svc._to_dict(review)


@router.get("")
def list_reviews(
    keyword: Optional[str] = Query(None, max_length=100),
    project_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    assignee_only: bool = Query(False, description="仅看待我会签"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:read")),
):
    """设计评审会签队列。"""
    svc = _svc(db, user)
    result = _call(
        svc.list_reviews,
        keyword=keyword,
        project_id=project_id,
        status_filter=status,
        assignee_only=assignee_only,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(result["items"], result["total"])


@router.get("/{review_id}", response_model=DesignReviewGateResponse)
def get_review(
    review_id: int = Path(..., description="评审单ID"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:read")),
):
    svc = _svc(db, user)
    review = _call(svc.get, review_id)
    return svc._to_dict(review)


@router.post("/{review_id}/submit", response_model=DesignReviewGateResponse)
def submit_review(
    review_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:update")),
):
    """提交三方会签。"""
    svc = _svc(db, user)
    review = _call(svc.submit, review_id)
    return svc._to_dict(review)


@router.post(
    "/{review_id}/signoffs/{discipline}",
    response_model=DesignReviewGateResponse,
)
def signoff_review(
    body: DesignReviewSignoffRequest,
    review_id: int = Path(...),
    discipline: str = Path(..., description="MECHANICAL/ELECTRICAL/SOFTWARE"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:update")),
):
    """机/电/软责任人会签。"""
    svc = _svc(db, user)
    review = _call(svc.signoff, review_id, discipline, body)
    return svc._to_dict(review)


@router.get("/{review_id}/gate-status", response_model=GateStatusResponse)
def gate_status(
    review_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("project:read")),
):
    """查询是否允许冻结 BOM 基线。"""
    svc = _svc(db, user)
    return _call(svc.gate_status, review_id)
