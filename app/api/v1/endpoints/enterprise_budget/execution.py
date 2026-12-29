# -*- coding: utf-8 -*-
"""阈值、占用核销与调剂 API。"""

from typing import Optional

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.enterprise_budget.common import handle, router, tenant_id
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.enterprise_budget import (
    AdjustmentApproveRequest,
    AdjustmentCreate,
    AdjustmentResponse,
    AvailabilityCheckRequest,
    ReserveRequest,
    ThresholdResponse,
    ThresholdUpdate,
)
from app.services.enterprise_budget import adjustment, availability, reservation
from app.services.enterprise_budget.errors import EnterpriseBudgetError
from app.services.enterprise_budget.money import money


@router.get("/thresholds", response_model=ThresholdResponse)
def get_threshold(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    row = availability.get_or_create_threshold(db, tenant_id(current_user))
    db.commit()
    return row


@router.put("/thresholds", response_model=ThresholdResponse)
def put_threshold(
    body: ThresholdUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    row = availability.update_threshold(
        db,
        tenant_id(current_user),
        yellow_pct=body.yellow_pct,
        red_pct=body.red_pct,
        hard_block=body.hard_block,
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/availability/check")
def check_availability(
    body: AvailabilityCheckRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    try:
        snap = availability.check_availability(
            db, tenant_id(current_user), body.line_id, body.amount
        )
        return {k: (str(v) if hasattr(v, "quantize") else v) for k, v in snap.items()}
    except EnterpriseBudgetError as exc:
        raise handle(exc) from exc


@router.post("/reservations", status_code=201)
def create_reservation(
    body: ReserveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    try:
        row = reservation.reserve(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            line_id=body.line_id,
            amount=body.amount,
            ref_type=body.ref_type,
            ref_id=body.ref_id,
            remark=body.remark,
        )
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "line_id": row.line_id,
            "amount": str(money(row.amount)),
            "status": row.status,
        }
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/reservations/{reservation_id}/post")
def post_reservation(
    reservation_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    try:
        row = reservation.post(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            reservation_id=reservation_id,
        )
        db.commit()
        return {"id": row.id, "status": row.status}
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/reservations/{reservation_id}/release")
def release_reservation(
    reservation_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    try:
        row = reservation.release(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            reservation_id=reservation_id,
        )
        db.commit()
        return {"id": row.id, "status": row.status}
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.get("/adjustments")
def list_adjustments(
    fiscal_year: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    rows = adjustment.list_adjustments(
        db, tenant_id(current_user), fiscal_year=fiscal_year, status=status
    )
    total = len(rows)
    page = rows[pagination.offset : pagination.offset + pagination.limit]
    items = [AdjustmentResponse.model_validate(r).model_dump(mode="json") for r in page]
    return pagination.to_response(items, total)


@router.post("/adjustments", status_code=201)
def create_adjustment(
    body: AdjustmentCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:create")),
):
    try:
        row = adjustment.create_adjustment(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            adjustment_type=body.adjustment_type,
            fiscal_year=body.fiscal_year,
            to_line_id=body.to_line_id,
            amount=body.amount,
            reason=body.reason,
            from_line_id=body.from_line_id,
        )
        db.commit()
        db.refresh(row)
        return AdjustmentResponse.model_validate(row).model_dump(mode="json")
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/adjustments/{adjustment_id}/submit")
def submit_adjustment(
    adjustment_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:update")),
):
    try:
        row = adjustment.submit_adjustment(
            db,
            tenant_id=tenant_id(current_user),
            actor_id=current_user.id,
            adjustment_id=adjustment_id,
        )
        db.commit()
        return AdjustmentResponse.model_validate(row).model_dump(mode="json")
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc


@router.post("/adjustments/{adjustment_id}/approve")
def approve_adjustment(
    body: AdjustmentApproveRequest,
    adjustment_id: int = Path(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:approve")),
):
    tid = tenant_id(current_user)
    try:
        if body.approved:
            row = adjustment.approve_adjustment(
                db,
                tenant_id=tid,
                actor_id=current_user.id,
                adjustment_id=adjustment_id,
                note=body.note,
            )
        else:
            row = adjustment.reject_adjustment(
                db,
                tenant_id=tid,
                actor_id=current_user.id,
                adjustment_id=adjustment_id,
                note=body.note,
            )
        db.commit()
        return AdjustmentResponse.model_validate(row).model_dump(mode="json")
    except EnterpriseBudgetError as exc:
        db.rollback()
        raise handle(exc) from exc
