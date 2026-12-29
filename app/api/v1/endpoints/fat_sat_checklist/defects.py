# -*- coding: utf-8 -*-
"""FAT/SAT 缺陷闭环 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fat_sat_checklist import DefectClose, DefectUpdate
from app.services.fat_sat_checklist import FatSatDefectService
from app.services.fat_sat_checklist.serializers import serialize_defect

router = APIRouter()


def _svc(db: Session, user: User) -> FatSatDefectService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FatSatDefectService(db, user.tenant_id)


@router.get("/defects", response_model=ResponseModel)
def list_defects(
    run_id: Optional[int] = Query(None),
    only_open: bool = Query(True),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    rows, total = _svc(db, current_user).list_open_defects(
        run_id=run_id,
        only_open=only_open,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data=pagination.to_response([serialize_defect(r) for r in rows], total)
    )


@router.get("/defects/{defect_id}", response_model=ResponseModel)
def get_defect(
    defect_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    try:
        defect = _svc(db, current_user).get_defect(defect_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=serialize_defect(defect))


@router.put("/defects/{defect_id}", response_model=ResponseModel)
def update_defect(
    defect_id: int,
    body: DefectUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:update")),
):
    try:
        defect = _svc(db, current_user).update_defect(defect_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(message="缺陷已更新", data=serialize_defect(defect))


@router.post("/defects/{defect_id}/close", response_model=ResponseModel)
def close_defect(
    defect_id: int,
    body: DefectClose,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:update")),
):
    try:
        defect = _svc(db, current_user).close_defect(
            defect_id, body, rechecked_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(message="缺陷已闭环", data=serialize_defect(defect))
