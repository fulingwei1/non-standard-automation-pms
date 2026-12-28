# -*- coding: utf-8 -*-
"""FAT/SAT 发货/终验门禁只读校验 API。"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.services.fat_sat_checklist import FatSatGateService

router = APIRouter()


def _svc(db: Session, user: User) -> FatSatGateService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FatSatGateService(db, user.tenant_id)


@router.get("/gate/shipment/{project_id}", response_model=ResponseModel)
def shipment_gate(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    """发货前检查：未通过 FAT 放行则拦发货。"""
    data = _svc(db, current_user).check_shipment_gate(project_id)
    return ResponseModel(data=data)


@router.get("/gate/final/{project_id}", response_model=ResponseModel)
def final_gate(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    """终验前提示：未通过 SAT 放行则标红风险。"""
    data = _svc(db, current_user).check_final_gate(project_id)
    return ResponseModel(data=data)
