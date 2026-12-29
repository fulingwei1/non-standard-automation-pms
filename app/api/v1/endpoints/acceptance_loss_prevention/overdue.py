# -*- coding: utf-8 -*-
"""超期未验收 / 视同验收催签台账 API。"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import ReminderCreate, ReminderResponse
from app.services.acceptance_loss_prevention import OverdueAcceptanceService

router = APIRouter()


@router.get("/overdue-ledger")
async def overdue_ledger(
    risk_only: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> List[Dict[str, Any]]:
    tenant_id = require_tenant_id(current_user)
    svc = OverdueAcceptanceService(db, tenant_id)
    return svc.ledger(risk_only=risk_only)


@router.get("/reminders")
async def list_reminders(
    project_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> List[Dict[str, Any]]:
    tenant_id = require_tenant_id(current_user)
    svc = OverdueAcceptanceService(db, tenant_id)
    return svc.list_reminders(project_id=project_id)


@router.post("/reminders", response_model=ReminderResponse)
async def create_reminder(
    body: ReminderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:create")),
):
    tenant_id = require_tenant_id(current_user)
    svc = OverdueAcceptanceService(db, tenant_id)
    try:
        return svc.create_reminder(body, created_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/projects/{project_id}/overdue-status")
async def project_overdue_status(
    project_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    from app.models.project.core import Project

    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    svc = OverdueAcceptanceService(db, tenant_id)
    result = svc.evaluate_project(project)
    if not result:
        return {
            "project_id": project_id,
            "has_final_acceptance": True,
            "status_label": "ACCEPTED",
            "risk_level": "LOW",
        }
    return result
