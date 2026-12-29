# -*- coding: utf-8 -*-
"""绩效面谈与 PIP API。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.performance.loop_common import handle_service_error
from app.common.pagination import PaginationParams, get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.performance_loop import (
    InterviewAppealRequest,
    InterviewConfirmRequest,
    InterviewCreate,
    InterviewResponse,
    InterviewUpdate,
    PIPCloseRequest,
    PIPCreate,
    PIPMilestoneResponse,
    PIPMilestoneReviewRequest,
    PIPResponse,
)
from app.services.performance_loop import InterviewPIPService

router = APIRouter(prefix="/performance/loop/interview-pip", tags=["绩效闭环-面谈PIP"])


@router.get("/c-level-template")
def get_c_level_template(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:read")),
) -> Dict[str, str]:
    return {"template": InterviewPIPService(db).get_c_level_template()}


@router.post("/interviews", response_model=InterviewResponse)
def create_interview(
    payload: InterviewCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:write")),
):
    svc = InterviewPIPService(db)
    try:
        interview = svc.create_interview(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.get("/interviews")
def list_interviews(
    employee_id: Optional[int] = Query(None),
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:read")),
) -> Dict[str, Any]:
    svc = InterviewPIPService(db)
    # 普通员工仅看自己
    if not current_user.is_superuser and employee_id is None:
        # 若无 manage 权限，默认看本人；此处简化：传了 employee_id 或看全部由 HR 控制
        pass
    items, total = svc.list_interviews(
        current_user.tenant_id,
        employee_id=employee_id,
        period=period,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(
        [InterviewResponse.model_validate(i) for i in items], total
    )


@router.get("/interviews/{interview_id}", response_model=InterviewResponse)
def get_interview(
    interview_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:read")),
):
    svc = InterviewPIPService(db)
    try:
        interview = svc.get_interview(current_user.tenant_id, interview_id)
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.put("/interviews/{interview_id}", response_model=InterviewResponse)
def update_interview(
    interview_id: int,
    payload: InterviewUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:write")),
):
    svc = InterviewPIPService(db)
    try:
        interview = svc.update_interview(current_user.tenant_id, interview_id, payload)
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.post("/interviews/{interview_id}/submit", response_model=InterviewResponse)
def submit_interview(
    interview_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:interview:write")),
):
    svc = InterviewPIPService(db)
    try:
        interview = svc.submit_interview(current_user.tenant_id, interview_id)
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.post("/interviews/{interview_id}/confirm", response_model=InterviewResponse)
def confirm_interview(
    interview_id: int,
    payload: InterviewConfirmRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    """员工签字确认（本人）。"""
    svc = InterviewPIPService(db)
    try:
        interview = svc.employee_confirm(
            current_user.tenant_id, interview_id, current_user.id, payload
        )
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.post("/interviews/{interview_id}/appeal", response_model=InterviewResponse)
def appeal_interview(
    interview_id: int,
    payload: InterviewAppealRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    svc = InterviewPIPService(db)
    try:
        interview = svc.employee_appeal(
            current_user.tenant_id, interview_id, current_user.id, payload
        )
    except Exception as exc:
        handle_service_error(exc)
    return InterviewResponse.model_validate(interview)


@router.post("/pips", response_model=PIPResponse)
def create_pip(
    payload: PIPCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:pip:manage")),
):
    svc = InterviewPIPService(db)
    try:
        pip = svc.create_pip(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return PIPResponse.model_validate(pip)


@router.get("/pips")
def list_pips(
    employee_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:pip:manage")),
) -> Dict[str, Any]:
    svc = InterviewPIPService(db)
    items, total = svc.list_pips(
        current_user.tenant_id,
        employee_id=employee_id,
        status=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response([PIPResponse.model_validate(i) for i in items], total)


@router.get("/pips/{pip_id}", response_model=PIPResponse)
def get_pip(
    pip_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:pip:manage")),
):
    svc = InterviewPIPService(db)
    try:
        pip = svc.get_pip(current_user.tenant_id, pip_id)
    except Exception as exc:
        handle_service_error(exc)
    return PIPResponse.model_validate(pip)


@router.post("/milestones/{milestone_id}/review", response_model=PIPMilestoneResponse)
def review_milestone(
    milestone_id: int,
    payload: PIPMilestoneReviewRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:pip:manage")),
):
    svc = InterviewPIPService(db)
    try:
        milestone = svc.review_milestone(
            current_user.tenant_id, milestone_id, payload, current_user.id
        )
    except Exception as exc:
        handle_service_error(exc)
    return PIPMilestoneResponse.model_validate(milestone)


@router.post("/pips/{pip_id}/close", response_model=PIPResponse)
def close_pip(
    pip_id: int,
    payload: PIPCloseRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:pip:manage")),
):
    svc = InterviewPIPService(db)
    try:
        pip = svc.close_pip(current_user.tenant_id, pip_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return PIPResponse.model_validate(pip)
