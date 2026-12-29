# -*- coding: utf-8 -*-
"""目标对齐与信心指数 API。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.performance.loop_common import handle_service_error
from app.common.pagination import PaginationParams, get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.performance_loop import (
    GoalAlignmentCreate,
    GoalAlignmentResponse,
    GoalConfidenceCreate,
    GoalConfidenceResponse,
)
from app.services.performance_loop import GoalAlignmentService

router = APIRouter(prefix="/performance/loop/goal-alignment", tags=["绩效闭环-目标对齐"])


@router.post("/links", response_model=GoalAlignmentResponse)
def create_alignment_link(
    payload: GoalAlignmentCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:write")),
):
    svc = GoalAlignmentService(db)
    try:
        link = svc.create_link(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return GoalAlignmentResponse.model_validate(link)


@router.get("/links")
def list_alignment_links(
    goal_type: Optional[str] = Query(None),
    goal_id: Optional[int] = Query(None),
    alignment_type: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:read")),
) -> Dict[str, Any]:
    svc = GoalAlignmentService(db)
    items, total = svc.list_links(
        current_user.tenant_id,
        goal_type=goal_type,
        goal_id=goal_id,
        alignment_type=alignment_type,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(
        [GoalAlignmentResponse.model_validate(i) for i in items], total
    )


@router.delete("/links/{link_id}", response_model=GoalAlignmentResponse)
def deactivate_alignment_link(
    link_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:write")),
):
    svc = GoalAlignmentService(db)
    try:
        link = svc.deactivate_link(current_user.tenant_id, link_id)
    except Exception as exc:
        handle_service_error(exc)
    return GoalAlignmentResponse.model_validate(link)


@router.post("/confidence", response_model=GoalConfidenceResponse)
def record_confidence(
    payload: GoalConfidenceCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:write")),
):
    svc = GoalAlignmentService(db)
    try:
        record = svc.record_confidence(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return GoalConfidenceResponse.model_validate(record)


@router.get("/confidence/current", response_model=Optional[GoalConfidenceResponse])
def get_current_confidence(
    goal_type: str = Query(...),
    goal_id: int = Query(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:read")),
):
    svc = GoalAlignmentService(db)
    record = svc.get_current_confidence(goal_type, goal_id)
    if not record:
        return None
    return GoalConfidenceResponse.model_validate(record)


@router.get("/confidence/history")
def list_confidence_history(
    goal_type: str = Query(...),
    goal_id: int = Query(...),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:goal:read")),
) -> Dict[str, Any]:
    svc = GoalAlignmentService(db)
    items, total = svc.list_confidence_history(
        goal_type, goal_id, offset=pagination.offset, limit=pagination.limit
    )
    return pagination.to_response(
        [GoalConfidenceResponse.model_validate(i) for i in items], total
    )
