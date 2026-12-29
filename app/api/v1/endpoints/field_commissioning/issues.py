# -*- coding: utf-8 -*-
"""现场调试问题、转 ECN、知识库 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.modules.ecn.api.utils import build_ecn_response
from app.schemas.common import ResponseModel
from app.schemas.field_commissioning import IssueClose, IssueCreate, IssueEcnRequest
from app.services.field_commissioning import FieldIssueService
from app.services.field_commissioning.serializers import (
    serialize_issue,
    serialize_knowledge,
)

router = APIRouter()


def _svc(db: Session, user: User) -> FieldIssueService:
    if user.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="当前用户缺少租户上下文")
    return FieldIssueService(db, user.tenant_id)


def _err(exc: ValueError, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(code, detail=str(exc))


def _reporter(user: User) -> str:
    return str(user.id or user.username or "unknown")


@router.post("/tasks/{task_id}/issues", response_model=ResponseModel, status_code=201)
def report_issue(
    task_id: int,
    body: IssueCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        issue = _svc(db, current_user).report_issue(
            task_id, body, reported_by=_reporter(current_user)
        )
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(message="问题已上报", data=serialize_issue(issue))


@router.post("/issues/{issue_id}/ecn", response_model=ResponseModel, status_code=201)
def escalate_issue_to_ecn(
    issue_id: int,
    body: IssueEcnRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        issue, ecn = _svc(db, current_user).escalate_to_ecn(issue_id, body, current_user)
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(
        message="已关联/发起 ECN",
        data={"issue": serialize_issue(issue), "ecn": build_ecn_response(db, ecn)},
    )


@router.post("/issues/{issue_id}/close", response_model=ResponseModel)
def close_issue(
    issue_id: int,
    body: IssueClose,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:update")),
):
    try:
        issue, knowledge = _svc(db, current_user).close_issue(
            issue_id, body, actor_id=current_user.id
        )
    except ValueError as exc:
        raise _err(exc) from exc
    return ResponseModel(
        message="问题已关闭",
        data={
            "issue": serialize_issue(issue),
            "knowledge": serialize_knowledge(knowledge) if knowledge else None,
        },
    )


@router.get("/knowledge", response_model=ResponseModel)
def search_knowledge(
    keyword: Optional[str] = Query(None),
    machine_model: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("field_commissioning:read")),
):
    rows, total = _svc(db, current_user).search_knowledge(
        keyword=keyword,
        machine_model=machine_model,
        category=category,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data=pagination.to_response([serialize_knowledge(r) for r in rows], total)
    )
