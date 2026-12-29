# -*- coding: utf-8 -*-
"""现场调试工时差旅填报 API。"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.field_commissioning import TimeExpenseCreate
from app.services.field_commissioning import FieldExpenseService, FieldTaskService
from app.services.field_commissioning.serializers import serialize_expense, serialize_task

router = APIRouter()


def _expense_svc(db: Session, user: User) -> FieldExpenseService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FieldExpenseService(db, user.tenant_id)


def _task_svc(db: Session, user: User) -> FieldTaskService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FieldTaskService(db, user.tenant_id)


@router.post("/tasks/{task_id}/expenses", response_model=ResponseModel, status_code=201)
def create_expense(
    task_id: int,
    body: TimeExpenseCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        expense = _expense_svc(db, current_user).create_expense(
            task_id, body, created_by=current_user.id
        )
        task = _task_svc(db, current_user).get_task(task_id)
        budget = _task_svc(db, current_user).budget_summary(task)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(
        message="工时/差旅已归集",
        data={
            "expense": serialize_expense(expense),
            "budget_summary": budget,
            "task": serialize_task(task, budget=budget),
        },
    )
