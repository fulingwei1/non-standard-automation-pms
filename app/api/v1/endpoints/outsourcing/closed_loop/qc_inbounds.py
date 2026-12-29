# -*- coding: utf-8 -*-
"""外协闭环：质检入库 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.outsourcing_closed_loop import (
    QcInboundCreate,
    QcInboundResponse,
    QcInboundUpdate,
)
from app.services.outsourcing_closed_loop.constants import PERM_CREATE, PERM_READ
from app.services.outsourcing_closed_loop.qc_service import QcInboundService

router = APIRouter()


@router.get("/qc-inbounds")
def list_qc_inbounds(
    keyword: Optional[str] = Query(None),
    order_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    vendor_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """质检入库单列表。"""
    data = QcInboundService(db).list_inbounds(
        current_user, pagination, keyword, order_id, project_id, vendor_id, status
    )
    data["items"] = [QcInboundResponse.model_validate(row) for row in data["items"]]
    return data


@router.post("/qc-inbounds", response_model=QcInboundResponse)
def create_qc_inbound(
    data: QcInboundCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """创建质检入库单。"""
    return QcInboundService(db).create_inbound(data, current_user)


@router.get("/qc-inbounds/{inbound_id}", response_model=QcInboundResponse)
def get_qc_inbound(
    inbound_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """质检入库单详情。"""
    return QcInboundService(db).get_inbound(inbound_id, current_user)


@router.put("/qc-inbounds/{inbound_id}", response_model=QcInboundResponse)
def update_qc_inbound(
    inbound_id: int,
    data: QcInboundUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """更新草稿质检入库单。"""
    return QcInboundService(db).update_inbound(inbound_id, data, current_user)


@router.post("/qc-inbounds/{inbound_id}/confirm", response_model=QcInboundResponse)
def confirm_qc_inbound(
    inbound_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """确认质检入库并核销发料余额。"""
    return QcInboundService(db).confirm_inbound(inbound_id, current_user)
