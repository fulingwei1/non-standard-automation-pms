# -*- coding: utf-8 -*-
"""1对1 辅导与 Check-in API。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.performance.loop_common import handle_service_error
from app.common.pagination import PaginationParams, get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.performance_loop import (
    CoachingActionItemResponse,
    CoachingSessionCreate,
    CoachingSessionResponse,
    CoachingSessionUpdate,
)
from app.services.performance_loop import CoachingService

router = APIRouter(prefix="/performance/loop/coaching", tags=["绩效闭环-辅导"])


@router.post("/sessions", response_model=CoachingSessionResponse)
def create_coaching_session(
    payload: CoachingSessionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:write")),
):
    svc = CoachingService(db)
    try:
        session = svc.create_session(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return CoachingSessionResponse.model_validate(session)


@router.get("/sessions")
def list_coaching_sessions(
    employee_id: Optional[int] = Query(None),
    manager_id: Optional[int] = Query(None),
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:read")),
) -> Dict[str, Any]:
    svc = CoachingService(db)
    items, total = svc.list_sessions(
        current_user.tenant_id,
        employee_id=employee_id,
        manager_id=manager_id,
        period=period,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(
        [CoachingSessionResponse.model_validate(i) for i in items], total
    )


@router.get("/sessions/{session_id}", response_model=CoachingSessionResponse)
def get_coaching_session(
    session_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:read")),
):
    svc = CoachingService(db)
    try:
        session = svc.get_session(current_user.tenant_id, session_id)
    except Exception as exc:
        handle_service_error(exc)
    return CoachingSessionResponse.model_validate(session)


@router.put("/sessions/{session_id}", response_model=CoachingSessionResponse)
def update_coaching_session(
    session_id: int,
    payload: CoachingSessionUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:write")),
):
    svc = CoachingService(db)
    try:
        session = svc.update_session(current_user.tenant_id, session_id, payload)
    except Exception as exc:
        handle_service_error(exc)
    return CoachingSessionResponse.model_validate(session)


@router.post("/sessions/{session_id}/complete", response_model=CoachingSessionResponse)
def complete_coaching_session(
    session_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:write")),
):
    svc = CoachingService(db)
    try:
        session = svc.complete_session(current_user.tenant_id, session_id)
    except Exception as exc:
        handle_service_error(exc)
    return CoachingSessionResponse.model_validate(session)


@router.post(
    "/action-items/{item_id}/complete", response_model=CoachingActionItemResponse
)
def complete_action_item(
    item_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:coaching:write")),
):
    svc = CoachingService(db)
    try:
        item = svc.complete_action_item(current_user.tenant_id, item_id)
    except Exception as exc:
        handle_service_error(exc)
    return CoachingActionItemResponse.model_validate(item)
