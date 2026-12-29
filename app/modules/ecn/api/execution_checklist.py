# -*- coding: utf-8 -*-
"""ECN 落地执行核销清单 API。"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.ecn.services.execution_checklist_service import ExecutionChecklistService
from app.schemas.common import ResponseModel
from app.schemas.ecn_advanced_loop import ChecklistItemUpdate

router = APIRouter()


def _svc(db: Session) -> ExecutionChecklistService:
    return ExecutionChecklistService(db)


@router.post(
    "/ecns/{ecn_id}/execution-checklist/init",
    response_model=ResponseModel,
    summary="初始化四阶段核销清单（幂等）",
)
def init_execution_checklist(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:checklist:write")),
) -> Any:
    try:
        data = _svc(db).ensure_initialized(
            ecn_id, tenant_id=getattr(current_user, "tenant_id", None)
        )
        return ResponseModel(code=200, message="核销清单已就绪", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/execution-checklist",
    response_model=ResponseModel,
    summary="获取落地执行核销清单",
)
def get_execution_checklist(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:checklist:read")),
) -> Any:
    try:
        data = _svc(db).get_checklist(ecn_id)
        return ResponseModel(code=200, message="ok", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put(
    "/ecns/execution-checklist/{item_id}",
    response_model=ResponseModel,
    summary="勾选/更新核销项",
)
def update_checklist_item(
    item_id: int,
    req: ChecklistItemUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:checklist:write")),
) -> Any:
    try:
        data = _svc(db).update_item(
            item_id,
            user_id=current_user.id,
            **req.model_dump(exclude_unset=True),
        )
        return ResponseModel(code=200, message="核销项已更新", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
