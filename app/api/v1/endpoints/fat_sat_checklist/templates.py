# -*- coding: utf-8 -*-
"""FAT/SAT 点检模板 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fat_sat_checklist import (
    TemplateCreate,
    TemplateItemCreate,
    TemplateItemUpdate,
    TemplateUpdate,
)
from app.services.fat_sat_checklist import FatSatTemplateService
from app.services.fat_sat_checklist.serializers import (
    serialize_template,
    serialize_template_item,
)

router = APIRouter()


def _svc(db: Session, user: User) -> FatSatTemplateService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FatSatTemplateService(db, user.tenant_id)


def _err(exc: ValueError) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/groups", response_model=ResponseModel)
def list_groups(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    return ResponseModel(data=_svc(db, current_user).list_groups())


@router.get("/templates", response_model=ResponseModel)
def list_templates(
    checklist_type: Optional[str] = Query(None),
    equipment_type: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    active_only: bool = Query(True),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    rows, total = _svc(db, current_user).list_templates(
        checklist_type=checklist_type,
        equipment_type=equipment_type,
        keyword=keyword,
        active_only=active_only,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data=pagination.to_response([serialize_template(r) for r in rows], total)
    )


@router.post("/templates", response_model=ResponseModel, status_code=201)
def create_template(
    body: TemplateCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:manage")),
):
    try:
        template = _svc(db, current_user).create_template(body, created_by=current_user.id)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="模板已创建", data=serialize_template(template))


@router.get("/templates/{template_id}", response_model=ResponseModel)
def get_template(
    template_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:read")),
):
    try:
        template = _svc(db, current_user).get_template(template_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=serialize_template(template))


@router.put("/templates/{template_id}", response_model=ResponseModel)
def update_template(
    template_id: int,
    body: TemplateUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:manage")),
):
    try:
        template = _svc(db, current_user).update_template(template_id, body)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="模板已更新", data=serialize_template(template))


@router.post("/templates/{template_id}/items", response_model=ResponseModel, status_code=201)
def add_template_item(
    template_id: int,
    body: TemplateItemCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:manage")),
):
    try:
        item = _svc(db, current_user).add_item(template_id, body)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="检查项已添加", data=serialize_template_item(item))


@router.put("/template-items/{item_id}", response_model=ResponseModel)
def update_template_item(
    item_id: int,
    body: TemplateItemUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:manage")),
):
    try:
        item = _svc(db, current_user).update_item(item_id, body)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="检查项已更新", data=serialize_template_item(item))


@router.delete("/template-items/{item_id}", response_model=ResponseModel)
def delete_template_item(
    item_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("fat_sat_checklist:manage")),
):
    try:
        _svc(db, current_user).delete_item(item_id)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="检查项已删除")
