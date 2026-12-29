# -*- coding: utf-8 -*-
"""技术协议核心验收指标 API。"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import TechMetricCreate, TechMetricResponse
from app.services.acceptance_loss_prevention import TechMetricService

router = APIRouter()


@router.get("/tech-metrics", response_model=List[TechMetricResponse])
async def list_tech_metrics(
    project_id: Optional[int] = Query(None),
    template_id: Optional[int] = Query(None),
    phase: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
):
    tenant_id = require_tenant_id(current_user)
    svc = TechMetricService(db, tenant_id)
    return svc.list_metrics(
        project_id=project_id, template_id=template_id, phase=phase
    )


@router.post("/tech-metrics", response_model=TechMetricResponse)
async def create_tech_metric(
    body: TechMetricCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:create")),
):
    tenant_id = require_tenant_id(current_user)
    svc = TechMetricService(db, tenant_id)
    try:
        return svc.create_metric(body, created_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
