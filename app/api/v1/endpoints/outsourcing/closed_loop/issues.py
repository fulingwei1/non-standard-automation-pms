# -*- coding: utf-8 -*-
"""外协闭环：发料单 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.outsourcing_closed_loop import (
    IssueCreate,
    IssueResponse,
    IssueUpdate,
    WipLedgerItem,
)
from app.services.outsourcing_closed_loop.constants import PERM_CREATE, PERM_READ
from app.services.outsourcing_closed_loop.issue_service import IssueService

router = APIRouter()


@router.get("/issues/wip-ledger")
def list_wip_ledger(
    keyword: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    vendor_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """在制发料台账。"""
    data = IssueService(db).list_wip_ledger(
        current_user, pagination, keyword, project_id, vendor_id
    )
    data["items"] = [WipLedgerItem.model_validate(row) for row in data["items"]]
    return data


@router.get("/issues")
def list_issues(
    keyword: Optional[str] = Query(None),
    order_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    vendor_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """发料单列表。"""
    data = IssueService(db).list_issues(
        current_user, pagination, keyword, order_id, project_id, vendor_id, status
    )
    data["items"] = [IssueResponse.model_validate(row) for row in data["items"]]
    return data


@router.post("/issues", response_model=IssueResponse)
def create_issue(
    data: IssueCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """创建发料单。"""
    return IssueService(db).create_issue(data, current_user)


@router.get("/issues/{issue_id}", response_model=IssueResponse)
def get_issue(
    issue_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """发料单详情。"""
    return IssueService(db).get_issue(issue_id, current_user)


@router.put("/issues/{issue_id}", response_model=IssueResponse)
def update_issue(
    issue_id: int,
    data: IssueUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """更新草稿发料单。"""
    return IssueService(db).update_issue(issue_id, data, current_user)


@router.post("/issues/{issue_id}/issue", response_model=IssueResponse)
def confirm_issue(
    issue_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """确认发料 DRAFT→ISSUED。"""
    return IssueService(db).confirm_issue(issue_id, current_user)
