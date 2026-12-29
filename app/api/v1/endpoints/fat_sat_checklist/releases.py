# -*- coding: utf-8 -*-
"""FAT/SAT 双签放行 API。"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fat_sat_checklist import CustomerSignRequest, InternalSignRequest
from app.services.fat_sat_checklist import FatSatReleaseService
from app.services.fat_sat_checklist.serializers import serialize_release

router = APIRouter()


def _svc(db: Session, user: User) -> FatSatReleaseService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FatSatReleaseService(db, user.tenant_id)


@router.post("/runs/{run_id}/sign/internal", response_model=ResponseModel)
def sign_internal(
    run_id: int,
    body: InternalSignRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:sign")),
):
    try:
        release = _svc(db, current_user).sign_internal(
            run_id, body, signer_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(message="内部签字完成", data=serialize_release(release))


@router.post("/runs/{run_id}/sign/customer", response_model=ResponseModel)
def sign_customer(
    run_id: int,
    body: CustomerSignRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:sign")),
):
    try:
        release = _svc(db, current_user).sign_customer(
            run_id, body, actor_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(message="客户签字完成，已放行", data=serialize_release(release))


@router.get("/releases/{release_id}", response_model=ResponseModel)
def get_release(
    release_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    try:
        release = _svc(db, current_user).get_release(release_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=serialize_release(release))
