# -*- coding: utf-8 -*-
"""FAT/SAT 点检执行单 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fat_sat_checklist import ResultUpdate, RunCreate
from app.services.fat_sat_checklist import FatSatRunService
from app.services.fat_sat_checklist.serializers import serialize_result, serialize_run

router = APIRouter()


def _svc(db: Session, user: User) -> FatSatRunService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FatSatRunService(db, user.tenant_id)


def _err(exc: ValueError, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(code, detail=str(exc))


@router.get("/runs", response_model=ResponseModel)
def list_runs(
    project_id: Optional[int] = Query(None),
    checklist_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    rows, total = _svc(db, current_user).list_runs(
        project_id=project_id,
        checklist_type=checklist_type,
        status=status_filter,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data=pagination.to_response(
            [serialize_run(r, with_results=False) for r in rows], total
        )
    )


@router.post("/runs", response_model=ResponseModel, status_code=201)
def create_run(
    body: RunCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:create")),
):
    try:
        run = _svc(db, current_user).create_run(body, created_by=current_user.id)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="点检执行单已创建", data=serialize_run(run))


@router.get("/runs/{run_id}", response_model=ResponseModel)
def get_run(
    run_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    try:
        run = _svc(db, current_user).get_run(run_id)
    except ValueError as exc:
        raise _err(exc, status.HTTP_404_NOT_FOUND) from exc
    return ResponseModel(data=serialize_run(run))


@router.post("/runs/{run_id}/start", response_model=ResponseModel)
def start_run(
    run_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:update")),
):
    try:
        run = _svc(db, current_user).start_run(run_id)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="点检已开始", data=serialize_run(run))


@router.put("/results/{result_id}", response_model=ResponseModel)
def update_result(
    result_id: int,
    body: ResultUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:update")),
):
    try:
        result = _svc(db, current_user).update_result(
            result_id, body, checked_by=current_user.id
        )
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="点检结果已保存", data=serialize_result(result))


@router.get("/runs/{run_id}/export", response_model=ResponseModel)
def export_run(
    run_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    try:
        data = _svc(db, current_user).export_checklist(run_id)
    except ValueError as exc:
        raise _err(exc, status.HTTP_404_NOT_FOUND) from exc
    return ResponseModel(data=data)
