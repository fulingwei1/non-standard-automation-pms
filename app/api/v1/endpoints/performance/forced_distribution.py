# -*- coding: utf-8 -*-
"""强制分布规则与校准看板 API。"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.performance.loop_common import handle_service_error
from app.common.pagination import PaginationParams, get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.performance_loop import (
    CalibrationAdjustmentCreate,
    CalibrationSessionCreate,
    CalibrationSessionResponse,
    ConfirmCalibrationRequest,
    DistributionBoardResponse,
    ForcedDistributionRuleCreate,
    ForcedDistributionRuleResponse,
    ForcedDistributionRuleUpdate,
)
from app.services.performance_loop import ForcedDistributionService

router = APIRouter(
    prefix="/performance/loop/forced-distribution", tags=["绩效闭环-强制分布"]
)


@router.post("/rules", response_model=ForcedDistributionRuleResponse)
def create_rule(
    payload: ForcedDistributionRuleCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        rule = svc.create_rule(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return ForcedDistributionRuleResponse.model_validate(rule)


@router.get("/rules")
def list_rules(
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
) -> Dict[str, Any]:
    svc = ForcedDistributionService(db)
    items, total = svc.list_rules(
        current_user.tenant_id,
        period=period,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(
        [ForcedDistributionRuleResponse.model_validate(i) for i in items], total
    )


@router.put("/rules/{rule_id}", response_model=ForcedDistributionRuleResponse)
def update_rule(
    rule_id: int,
    payload: ForcedDistributionRuleUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        rule = svc.update_rule(current_user.tenant_id, rule_id, payload)
    except Exception as exc:
        handle_service_error(exc)
    return ForcedDistributionRuleResponse.model_validate(rule)


@router.get("/board", response_model=DistributionBoardResponse)
def get_distribution_board(
    period: str = Query(...),
    scope_type: str = Query("COMPANY"),
    scope_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    """校准看板：只读，开关关闭时仍可查看（不拦截）。"""
    svc = ForcedDistributionService(db)
    board = svc.build_board(current_user.tenant_id, period, scope_type, scope_id)
    return DistributionBoardResponse(**board)


@router.post("/validate")
def validate_distribution(
    period: str = Query(...),
    scope_type: str = Query("COMPANY"),
    scope_id: Optional[int] = Query(None),
    executive_override: bool = Query(False),
    override_reason: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
) -> Dict[str, Any]:
    """强制分布校验。开关关闭时 skipped=True 不拦截。"""
    svc = ForcedDistributionService(db)
    return svc.validate_distribution(
        current_user.tenant_id,
        period,
        scope_type,
        scope_id,
        executive_override=executive_override,
        override_reason=override_reason,
    )


@router.post("/sessions", response_model=CalibrationSessionResponse)
def create_calibration_session(
    payload: CalibrationSessionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        session = svc.create_session(current_user.tenant_id, payload, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return CalibrationSessionResponse.model_validate(session)


@router.get("/sessions")
def list_calibration_sessions(
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
) -> Dict[str, Any]:
    svc = ForcedDistributionService(db)
    items, total = svc.list_sessions(
        current_user.tenant_id,
        period=period,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(
        [CalibrationSessionResponse.model_validate(i) for i in items], total
    )


@router.get("/sessions/{session_id}", response_model=CalibrationSessionResponse)
def get_calibration_session(
    session_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        session = svc.get_session(current_user.tenant_id, session_id)
    except Exception as exc:
        handle_service_error(exc)
    return CalibrationSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/adjustments", response_model=CalibrationSessionResponse
)
def add_adjustments(
    session_id: int,
    payload: List[CalibrationAdjustmentCreate],
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        session = svc.add_adjustments(
            current_user.tenant_id, session_id, payload, current_user.id
        )
    except Exception as exc:
        handle_service_error(exc)
    return CalibrationSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/confirm", response_model=CalibrationSessionResponse
)
def confirm_calibration(
    session_id: int,
    payload: ConfirmCalibrationRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    """最终确认：forced_distribution_enabled=true 时做强制分布校验。"""
    svc = ForcedDistributionService(db)
    try:
        session = svc.confirm_session(
            current_user.tenant_id, session_id, payload, current_user.id
        )
    except Exception as exc:
        handle_service_error(exc)
    return CalibrationSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/publish", response_model=CalibrationSessionResponse
)
def publish_calibration(
    session_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:distribution:manage")),
):
    svc = ForcedDistributionService(db)
    try:
        session = svc.publish_session(current_user.tenant_id, session_id, current_user.id)
    except Exception as exc:
        handle_service_error(exc)
    return CalibrationSessionResponse.model_validate(session)
