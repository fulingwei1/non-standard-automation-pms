# -*- coding: utf-8 -*-
"""工程师产能负荷与防冲突排程闭环 API。"""

from datetime import date
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.capacity_load_loop import (
    DisciplineProfileUpsert,
    StaffingApproveRequest,
    StaffingCreateRequest,
    WeekAllocationUpsert,
    WeeklyAvailabilityUpsert,
    WhatIfRequest,
)
from app.schemas.common import PaginatedResponse
from app.services.capacity_load_loop import conflicts, heatmap, staffing, whatif
from app.services.capacity_load_loop.constants import DISCIPLINES, DISCIPLINE_LABELS
from app.services.capacity_load_loop.errors import CapacityLoadError, IdempotentReplay

router = APIRouter(
    prefix="/resources/capacity-load",
    tags=["工程师产能负荷与防冲突"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("performance-hr")),
    ],
)


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(status_code=400, detail="当前用户缺少租户上下文")
    return int(user.tenant_id)


def _call(db: Session, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except IdempotentReplay as exc:
        db.rollback()
        payload = getattr(exc, "payload", None)
        if isinstance(payload, dict) and payload.get("id"):
            return payload
        raise HTTPException(status_code=409, detail="重复请求已忽略") from exc
    except CapacityLoadError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/meta/disciplines")
def list_disciplines(
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> Dict[str, Any]:
    _ = current_user
    return {
        "items": [
            {"code": d, "label": DISCIPLINE_LABELS[d]} for d in DISCIPLINES
        ],
        "thresholds": {"green_max": 0.85, "yellow_max": 1.0},
    }


@router.get("/heatmap")
def get_heatmap(
    weeks: int = Query(8, ge=4, le=12),
    anchor: Optional[date] = Query(None),
    discipline: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    return heatmap.build_heatmap(
        db,
        tenant_id,
        weeks=weeks,
        anchor=anchor,
        discipline=discipline,
        department_id=department_id,
        project_id=project_id,
    )


@router.post("/discipline-profiles")
def upsert_profile(
    body: DisciplineProfileUpsert,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:write")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    row = _call(
        db,
        heatmap.upsert_discipline_profile,
        tenant_id,
        body.engineer_id,
        body.primary_discipline,
        department_id=body.department_id,
        secondary_disciplines=body.secondary_disciplines,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "engineer_id": row.engineer_id,
        "primary_discipline": row.primary_discipline,
        "department_id": row.department_id,
    }


@router.post("/availability")
def upsert_availability(
    body: WeeklyAvailabilityUpsert,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:write")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    row = _call(
        db,
        heatmap.sync_availability,
        tenant_id,
        current_user.id,
        body.engineer_id,
        body.week_start,
        base_hours=body.base_hours,
        leave_hours=body.leave_hours,
        non_project_hours=body.non_project_hours,
        remark=body.remark,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "engineer_id": row.engineer_id,
        "week_start": row.week_start.isoformat(),
        "available_hours": float(row.available_hours),
        "leave_hours": float(row.leave_hours),
        "non_project_hours": float(row.non_project_hours),
    }


@router.post("/allocations")
def upsert_week_allocation(
    body: WeekAllocationUpsert,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:write")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    row = _call(
        db,
        heatmap.upsert_allocation,
        tenant_id,
        current_user.id,
        engineer_id=body.engineer_id,
        project_id=body.project_id,
        discipline=body.discipline,
        week_start=body.week_start,
        planned_hours=body.planned_hours,
        is_field_trip=body.is_field_trip,
        remark=body.remark,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "engineer_id": row.engineer_id,
        "project_id": row.project_id,
        "discipline": row.discipline,
        "week_start": row.week_start.isoformat(),
        "planned_hours": float(row.planned_hours),
        "source": row.source,
        "status": row.status,
    }


@router.post("/conflicts/detect")
def detect_conflicts(
    weeks: int = Query(8, ge=4, le=12),
    anchor: Optional[date] = Query(None),
    discipline: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    persist: bool = Query(True),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:write")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    result = _call(
        db,
        conflicts.detect_conflicts,
        tenant_id,
        weeks=weeks,
        anchor=anchor,
        discipline=discipline,
        department_id=department_id,
        project_id=project_id,
        persist=persist,
    )
    db.commit()
    return result


@router.get("/conflicts")
def list_conflicts(
    engineer_id: Optional[int] = Query(None),
    discipline: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    items = conflicts.list_open_conflicts(
        db, tenant_id, engineer_id=engineer_id, discipline=discipline
    )
    return {"total": len(items), "items": items}


@router.post("/what-if")
def run_what_if(
    body: WhatIfRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    return _call(
        db,
        whatif.simulate_project_intake,
        tenant_id,
        discipline_hours=[i.model_dump() for i in body.discipline_hours],
        start_week=body.start_week,
        end_week=body.end_week,
        weeks=body.weeks,
        department_id=body.department_id,
    )


@router.post("/staffing-requests")
def create_staffing(
    body: StaffingCreateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:request")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    result = _call(
        db,
        staffing.create_staffing_request,
        tenant_id,
        current_user.id,
        request_type=body.request_type,
        discipline=body.discipline,
        to_project_id=body.to_project_id,
        week_start=body.week_start,
        week_end=body.week_end,
        hours_per_week=body.hours_per_week,
        reason=body.reason,
        idempotency_key=body.idempotency_key,
        engineer_id=body.engineer_id,
        from_project_id=body.from_project_id,
        from_department_id=body.from_department_id,
        to_department_id=body.to_department_id,
        is_field_trip=body.is_field_trip,
        estimated_cost=body.estimated_cost,
        vendor_name=body.vendor_name,
        conflict_id=body.conflict_id,
        auto_submit=body.auto_submit,
    )
    db.commit()
    return result


@router.get("/staffing-requests", response_model=PaginatedResponse)
def list_staffing(
    pagination: PaginationParams = Depends(get_pagination_query),
    status: Optional[str] = Query(None),
    request_type: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> PaginatedResponse:
    tenant_id = _tenant_id(current_user)
    result = staffing.list_staffing_requests(
        db,
        tenant_id,
        status=status,
        request_type=request_type,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return PaginatedResponse(
        items=result["items"],
        total=result["total"],
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(result["total"]),
    )


@router.get("/staffing-requests/{request_id}")
def get_staffing(
    request_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:read")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    return _call(db, staffing.get_staffing_request, tenant_id, request_id)


@router.post("/staffing-requests/{request_id}/submit")
def submit_staffing(
    request_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:request")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    result = _call(
        db, staffing.submit_staffing_request, tenant_id, current_user.id, request_id
    )
    db.commit()
    return result


@router.post("/staffing-requests/{request_id}/approve")
def approve_staffing(
    request_id: int,
    body: StaffingApproveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:approve")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    from app.services.capacity_load_loop.staffing_approval import (
        decide_via_approval_engine,
    )

    result = _call(
        db,
        decide_via_approval_engine,
        tenant_id,
        current_user.id,
        request_id,
        approved=body.approved,
        note=body.note,
    )
    db.commit()
    return result


@router.post("/staffing-requests/{request_id}/execute")
def execute_staffing(
    request_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("capacity_load:approve")),
) -> Dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    result = _call(
        db, staffing.execute_staffing_request, tenant_id, current_user.id, request_id
    )
    db.commit()
    return result
