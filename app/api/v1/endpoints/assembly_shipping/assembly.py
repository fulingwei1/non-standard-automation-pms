# -*- coding: utf-8 -*-
"""装配联调进度 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.assembly_shipping.deps import assembly_service
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.assembly_shipping import (
    AssemblyAdvanceRequest,
    AssemblyTaskCreate,
    AssemblyTaskResponse,
    AssemblyTaskUpdate,
    BlockerCreate,
    BlockerResolve,
    BlockerResponse,
)
from app.schemas.common import ResponseModel

router = APIRouter(prefix="/assembly-tasks", tags=["assembly-shipping"])


@router.get("", response_model=ResponseModel)
def list_assembly_tasks(
    project_id: Optional[int] = Query(None),
    workshop_id: Optional[int] = Query(None),
    machine_id: Optional[int] = Query(None),
    stage: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:read")),
):
    svc = assembly_service(db, current_user)
    rows, total = svc.list_tasks(
        project_id=project_id,
        workshop_id=workshop_id,
        machine_id=machine_id,
        stage=stage,
        status=status_filter,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data={
            "items": [AssemblyTaskResponse.model_validate(r).model_dump() for r in rows],
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        }
    )


@router.post("", response_model=ResponseModel, status_code=status.HTTP_201_CREATED)
def create_assembly_task(
    body: AssemblyTaskCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:write")),
):
    try:
        task = assembly_service(db, current_user).create_task(body, current_user.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=AssemblyTaskResponse.model_validate(task).model_dump())


@router.get("/summary", response_model=ResponseModel)
def assembly_summary(
    project_id: Optional[int] = Query(None),
    workshop_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:read")),
):
    data = assembly_service(db, current_user).summary(
        project_id=project_id, workshop_id=workshop_id
    )
    return ResponseModel(data=data)


@router.get("/{task_id}", response_model=ResponseModel)
def get_assembly_task(
    task_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:read")),
):
    try:
        task = assembly_service(db, current_user).get_task(task_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=AssemblyTaskResponse.model_validate(task).model_dump())


@router.patch("/{task_id}", response_model=ResponseModel)
def update_assembly_task(
    task_id: int,
    body: AssemblyTaskUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:write")),
):
    try:
        task = assembly_service(db, current_user).update_task(task_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=AssemblyTaskResponse.model_validate(task).model_dump())


@router.post("/{task_id}/advance", response_model=ResponseModel)
def advance_assembly_stage(
    task_id: int,
    body: AssemblyAdvanceRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:write")),
):
    try:
        task = assembly_service(db, current_user).advance_stage(task_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=AssemblyTaskResponse.model_validate(task).model_dump())


@router.post("/{task_id}/blockers", response_model=ResponseModel)
def report_blocker(
    task_id: int,
    body: BlockerCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:write")),
):
    try:
        blocker = assembly_service(db, current_user).report_blocker(
            task_id, body, current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=BlockerResponse.model_validate(blocker).model_dump())


@router.post("/blockers/{blocker_id}/resolve", response_model=ResponseModel)
def resolve_blocker(
    blocker_id: int,
    body: BlockerResolve,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:assembly:write")),
):
    try:
        blocker = assembly_service(db, current_user).resolve_blocker(
            blocker_id, body, current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=BlockerResponse.model_validate(blocker).model_dump())
