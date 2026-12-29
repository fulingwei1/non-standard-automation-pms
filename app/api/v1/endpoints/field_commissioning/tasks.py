# -*- coding: utf-8 -*-
"""现场调试任务与检查清单 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.field_commissioning import ChecklistItemUpdate, TaskCreate, TaskUpdate
from app.services.field_commissioning import FieldTaskService
from app.services.field_commissioning.serializers import (
    serialize_checklist_item,
    serialize_task,
)

router = APIRouter()


def _svc(db: Session, user: User) -> FieldTaskService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FieldTaskService(db, user.tenant_id)


def _err(exc: ValueError, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(code, detail=str(exc))


@router.get("/tasks", response_model=ResponseModel)
def list_tasks(
    project_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    phase: Optional[str] = Query(None),
    assigned_user_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    mine: bool = Query(False, description="仅我的任务"),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:read")),
):
    assignee = assigned_user_id or (current_user.id if mine else None)
    rows, total = _svc(db, current_user).list_tasks(
        project_id=project_id,
        status=status_filter,
        phase=phase,
        assigned_user_id=assignee,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    svc = _svc(db, current_user)
    items = [
        serialize_task(t, budget=svc.budget_summary(t)) for t in rows
    ]
    return ResponseModel(data=pagination.to_response(items, total))


@router.post("/tasks", response_model=ResponseModel, status_code=201)
def create_task(
    body: TaskCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:create")),
):
    try:
        task = _svc(db, current_user).create_task(body, created_by=current_user.id)
    except ValueError as exc:
        raise _err(exc) from exc
    svc = _svc(db, current_user)
    return ResponseModel(
        message="现场调试任务已创建",
        data=serialize_task(task, with_details=True, budget=svc.budget_summary(task)),
    )


@router.get("/tasks/{task_id}", response_model=ResponseModel)
def get_task(
    task_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:read")),
):
    svc = _svc(db, current_user)
    try:
        task = svc.get_task(task_id)
    except ValueError as exc:
        raise _err(exc, status.HTTP_404_NOT_FOUND) from exc
    return ResponseModel(
        data=serialize_task(task, with_details=True, budget=svc.budget_summary(task))
    )


@router.patch("/tasks/{task_id}", response_model=ResponseModel)
def update_task(
    task_id: int,
    body: TaskUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        task = _svc(db, current_user).update_task(task_id, body)
    except ValueError as exc:
        detail = str(exc)
        # 不存在 → 404；非法状态流转 → 400
        code = (
            status.HTTP_404_NOT_FOUND
            if "不存在" in detail
            else status.HTTP_400_BAD_REQUEST
        )
        raise _err(exc, code) from exc
    svc = _svc(db, current_user)
    return ResponseModel(
        message="任务已更新",
        data=serialize_task(task, with_details=True, budget=svc.budget_summary(task)),
    )


@router.put("/checklist-items/{item_id}", response_model=ResponseModel)
def update_checklist_item(
    item_id: int,
    body: ChecklistItemUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        item = _svc(db, current_user).update_checklist_item(
            item_id, body, checked_by=current_user.id
        )
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="检查项已更新", data=serialize_checklist_item(item))


@router.get("/dashboard", response_model=ResponseModel)
def dashboard(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:read")),
):
    return ResponseModel(data=_svc(db, current_user).dashboard())
