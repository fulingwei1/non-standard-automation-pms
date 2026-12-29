# -*- coding: utf-8 -*-
"""FAT 发货硬门禁与特批放行 API。"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.endpoints.acceptance_loss_prevention.deps import require_tenant_id
from app.core.security import require_permission
from app.models.user import User
from app.schemas.acceptance_loss_prevention import FatGateOverrideCreate
from app.services.acceptance_loss_prevention import FatShipmentGateService

router = APIRouter()


@router.get("/fat-gate/projects/{project_id}")
async def check_fat_gate(
    project_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:read")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FatShipmentGateService(db, tenant_id)
    return svc.check_gate(project_id)


@router.post("/fat-gate/overrides")
async def create_fat_gate_override(
    body: FatGateOverrideCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("acceptance_loss:approve")),
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(current_user)
    svc = FatShipmentGateService(db, tenant_id)
    try:
        row = svc.create_override(body, submitted_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {
        "id": row.id,
        "project_id": row.project_id,
        "delivery_order_id": row.delivery_order_id,
        "reason": row.reason,
        "conditions": row.conditions,
        "is_active": row.is_active,
        "approval_status": row.approval_status,
        "approval_instance_id": row.approval_instance_id,
        "submitted_by": row.submitted_by,
        "approved_by": row.approved_by,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
    }
