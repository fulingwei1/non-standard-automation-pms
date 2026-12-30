# -*- coding: utf-8 -*-
"""调试预算烧钱预警 API。"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import BurnAlertHandle, BurnAlertResponse
from app.services.acceptance_loss_prevention import FieldBurnAlertService

router = APIRouter()


@router.get("/burn/dashboard")
async def burn_dashboard(
    alert_status: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> List[Dict[str, Any]]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldBurnAlertService(db, tenant_id)
    return svc.dashboard(status=alert_status)


@router.get("/burn/projects/{project_id}")
async def evaluate_burn(
    project_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldBurnAlertService(db, tenant_id)
    try:
        return svc.evaluate_project(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/burn/alerts/{alert_id}/handle", response_model=BurnAlertResponse)
async def handle_burn_alert(
    body: BurnAlertHandle,
    alert_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:update")),
):
    tenant_id = require_tenant_id(current_user)
    svc = FieldBurnAlertService(db, tenant_id)
    try:
        return svc.handle_alert(
            alert_id,
            status=body.status,
            intervention_note=body.intervention_note,
            stop_loss_action=body.stop_loss_action,
            user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
