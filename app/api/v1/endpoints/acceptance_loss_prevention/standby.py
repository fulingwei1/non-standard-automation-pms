# -*- coding: utf-8 -*-
"""客户原因窝工 / 超期驻场追费 API。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.common.pagination import get_pagination_query
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import (
    OverageVoCreate,
    StandbyConfirm,
    StandbyCreate,
    StandbyResponse,
)
from app.services.acceptance_loss_prevention import FieldStandbyService

router = APIRouter()


@router.get("/standbys")
async def list_standbys(
    project_id: Optional[int] = Query(None),
    task_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    return svc.list_standbys(
        project_id=project_id,
        task_id=task_id,
        status=status_filter,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.post("/standbys", response_model=StandbyResponse)
async def create_standby(
    body: StandbyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:create")),
):
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.create_standby(body, created_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/standbys/{standby_id}/confirm", response_model=StandbyResponse)
async def confirm_standby(
    body: StandbyConfirm,
    standby_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:update")),
):
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.confirm_standby(standby_id, body, confirmed_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/standbys/{standby_id}/void", response_model=StandbyResponse)
async def void_standby(
    standby_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:update")),
):
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.void_standby(standby_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/projects/{project_id}/cost-strip")
async def cost_strip_summary(
    project_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.cost_strip_summary(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/projects/{project_id}/overage-preview")
async def overage_preview(
    project_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.overage_preview(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/overage-vos")
async def generate_overage_vo(
    body: OverageVoCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:approve")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FieldStandbyService(db, tenant_id)
    try:
        return svc.generate_overage_vo(body, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
