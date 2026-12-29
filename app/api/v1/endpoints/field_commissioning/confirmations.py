# -*- coding: utf-8 -*-
"""客户现场签字确认 API。"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.field_commissioning import ConfirmationCreate
from app.services.field_commissioning import FieldConfirmationService
from app.services.field_commissioning.serializers import serialize_confirmation

router = APIRouter()


def _svc(db: Session, user: User) -> FieldConfirmationService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FieldConfirmationService(db, user.tenant_id)


@router.post(
    "/tasks/{task_id}/confirmations",
    response_model=ResponseModel,
    status_code=201,
)
def submit_confirmation(
    task_id: int,
    body: ConfirmationCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:sign")),
):
    try:
        row = _svc(db, current_user).submit_confirmation(
            task_id, body, created_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(
        message="客户确认单已提交并存证",
        data=serialize_confirmation(row),
    )
