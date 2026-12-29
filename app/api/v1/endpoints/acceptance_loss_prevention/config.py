# -*- coding: utf-8 -*-
"""租户止损配置与项目验收条款 API。"""

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import (
    ProjectTermsResponse,
    ProjectTermsUpsert,
    TenantConfigResponse,
    TenantConfigUpdate,
)
from app.services.acceptance_loss_prevention import AcceptanceLossConfigService

router = APIRouter()


@router.get("/config", response_model=TenantConfigResponse)
async def get_tenant_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
):
    tenant_id = require_tenant_id(current_user)
    svc = AcceptanceLossConfigService(db, tenant_id)
    return svc.get_or_create_tenant_config()


@router.put("/config", response_model=TenantConfigResponse)
async def update_tenant_config(
    body: TenantConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:manage")),
):
    tenant_id = require_tenant_id(current_user)
    svc = AcceptanceLossConfigService(db, tenant_id)
    try:
        return svc.update_tenant_config(body, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/projects/{project_id}/terms",
    response_model=ProjectTermsResponse,
)
async def get_project_terms(
    project_id: int = Path(..., description="项目ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
):
    tenant_id = require_tenant_id(current_user)
    svc = AcceptanceLossConfigService(db, tenant_id)
    row = svc.get_project_terms(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="未配置项目验收条款")
    return row


@router.put(
    "/projects/{project_id}/terms",
    response_model=ProjectTermsResponse,
)
async def upsert_project_terms(
    body: ProjectTermsUpsert,
    project_id: int = Path(..., description="项目ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:update")),
):
    tenant_id = require_tenant_id(current_user)
    svc = AcceptanceLossConfigService(db, tenant_id)
    try:
        return svc.upsert_project_terms(project_id, body, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
