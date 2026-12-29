# -*- coding: utf-8 -*-
"""预算编制版本 API。"""

from typing import Any, Dict, Optional

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.enterprise_budget.common import handle, plan_dict, router, tenant_id
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.enterprise_budget import (
    PlanApproveRequest,
    PlanCreate,
    PlanLinesUpdate,
    VersionCreateRequest,
)
from app.services.enterprise_budget import plan_service
from app.services.enterprise_budget.errors import EnterpriseBudgetError


@router.get("/plans", response_model=Dict[str, Any])
def list_plans(
    fiscal_year: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    scope_level: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    tid = tenant_id(current_user)
    rows = plan_service.list_plans(
        db, tid, fiscal_year=fiscal_year, status=status, scope_level=scope_level
    )
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response([plan_dict(p) for p in page_rows], total)


@router.post("/plans", response_model=Dict[str, Any], status_code=201)
def create_plan(
    body: PlanCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:create")),
):
    tid = tenant_id(current_user)
    try:
        plan = plan_service.create_plan(
            db,
            tenant_id=tid,
            actor_id=current_user.id,
            fiscal_year=body.fiscal_year,
            scope_level=body.scope_level,
            title=body.title,
            lines=[ln.model_dump() for ln in body.lines],
            department_id=body.department_id,
            department_name=body.department_name,
            remark=body.remark,
        )
        db.commit()
        db.refresh(plan)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.get("/plans/{plan_id}", response_model=Dict[str, Any])
def get_plan(
    plan_id: int = Path(..., description="编制ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    try:
        plan = plan_service.get_plan(db, tenant_id(current_user), plan_id)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        raise handle(exc) from exc


@router.put("/plans/{plan_id}/lines", response_model=Dict[str, Any])
def update_plan_lines(
    body: PlanLinesUpdate,
    plan_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    tid = tenant_id(current_user)
    try:
        plan = plan_service.update_draft_lines(
            db,
            tenant_id=tid,
            actor_id=current_user.id,
            plan_id=plan_id,
            lines=[ln.model_dump() for ln in body.lines],
        )
        db.commit()
        db.refresh(plan)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/plans/{plan_id}/submit", response_model=Dict[str, Any])
def submit_plan(
    plan_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    try:
        plan = plan_service.submit_plan(
            db, tenant_id=tenant_id(current_user), actor_id=current_user.id, plan_id=plan_id
        )
        db.commit()
        db.refresh(plan)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/plans/{plan_id}/approve", response_model=Dict[str, Any])
def approve_plan(
    body: PlanApproveRequest,
    plan_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:approve")),
):
    tid = tenant_id(current_user)
    try:
        if body.approved:
            plan = plan_service.approve_plan(
                db, tenant_id=tid, actor_id=current_user.id, plan_id=plan_id, note=body.note
            )
        else:
            plan = plan_service.reject_plan(
                db, tenant_id=tid, actor_id=current_user.id, plan_id=plan_id, note=body.note
            )
        db.commit()
        db.refresh(plan)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/plans/{plan_id}/versions", response_model=Dict[str, Any], status_code=201)
def create_version(
    body: VersionCreateRequest,
    plan_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:create")),
):
    try:
        plan = plan_service.create_adjustment_version(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            source_plan_id=plan_id,
            title=body.title,
        )
        db.commit()
        db.refresh(plan)
        return plan_dict(plan)
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc
