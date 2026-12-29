# -*- coding: utf-8 -*-
"""外协/供应商换图签收确认 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.ecn.services.supplier_notice_service import SupplierNoticeService
from app.schemas.common import ResponseModel
from app.schemas.ecn_advanced_loop import (
    SupplierNoticeAck,
    SupplierNoticeCreate,
    SupplierNoticeSend,
)

router = APIRouter()


def _svc(db: Session) -> SupplierNoticeService:
    return SupplierNoticeService(db)


@router.get(
    "/ecns/supplier-notices/pending",
    response_model=ResponseModel,
    summary="待签收/超时未签收列表",
)
def list_pending_supplier_notices(
    include_overdue: bool = Query(True),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:read")),
) -> Any:
    data = _svc(db).list_pending_ack(
        tenant_id=getattr(current_user, "tenant_id", None),
        include_overdue=include_overdue,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/ecns/{ecn_id}/supplier-notices",
    response_model=ResponseModel,
    summary="ECN 供应商换图签收单列表",
)
def list_supplier_notices(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:read")),
) -> Any:
    try:
        items = _svc(db).list_by_ecn(
            ecn_id, tenant_id=getattr(current_user, "tenant_id", None)
        )
        return ResponseModel(code=200, message="ok", data={"items": items})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/ecns/{ecn_id}/supplier-notices",
    response_model=ResponseModel,
    status_code=status.HTTP_201_CREATED,
    summary="手动发起供应商换图签收单",
)
def create_supplier_notice(
    ecn_id: int,
    req: Optional[SupplierNoticeCreate] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:write")),
) -> Any:
    req = req or SupplierNoticeCreate()
    try:
        data = _svc(db).create_notice(
            ecn_id,
            user_id=current_user.id,
            tenant_id=getattr(current_user, "tenant_id", None),
            **req.model_dump(),
        )
        return ResponseModel(code=201, message="签收通知单已创建", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/ecns/{ecn_id}/supplier-notices/auto-generate",
    response_model=ResponseModel,
    status_code=status.HTTP_201_CREATED,
    summary="按受影响订单自动生成签收通知单",
)
def auto_generate_supplier_notices(
    ecn_id: int,
    auto_send: bool = Query(False),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:write")),
) -> Any:
    try:
        data = _svc(db).auto_generate_from_ecn(
            ecn_id,
            user_id=current_user.id,
            tenant_id=getattr(current_user, "tenant_id", None),
            auto_send=auto_send,
        )
        return ResponseModel(code=201, message="已自动生成签收通知单", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/ecns/supplier-notices/{notice_id}/send",
    response_model=ResponseModel,
    summary="发送签收通知",
)
def send_supplier_notice(
    notice_id: int,
    req: Optional[SupplierNoticeSend] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:write")),
) -> Any:
    req = req or SupplierNoticeSend()
    try:
        data = _svc(db).send_notice(
            notice_id, ack_days=req.ack_days, sender_id=current_user.id
        )
        return ResponseModel(code=200, message="已发送", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/ecns/supplier-notices/{notice_id}/acknowledge",
    response_model=ResponseModel,
    summary="供应商签收确认（停旧启新留痕）",
)
def acknowledge_supplier_notice(
    notice_id: int,
    req: SupplierNoticeAck,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:supplier_notice:write")),
) -> Any:
    try:
        data = _svc(db).acknowledge(
            notice_id,
            acknowledged_by_name=req.acknowledged_by_name,
            ack_remark=req.ack_remark,
            stop_old_effective_at=req.stop_old_effective_at,
            start_new_effective_at=req.start_new_effective_at,
        )
        return ResponseModel(code=200, message="已签收确认", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
