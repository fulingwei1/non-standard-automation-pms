# -*- coding: utf-8 -*-
"""ECN 客户追加费用单（VO）API。"""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.ecn.services.variation_order_service import VariationOrderService
from app.schemas.common import ResponseModel
from app.schemas.ecn_variation_order import VariationOrderCreate, VariationOrderTransition

router = APIRouter()


def _service(db: Session) -> VariationOrderService:
    return VariationOrderService(db)


@router.post(
    "/ecns/{ecn_id}/variation-orders",
    response_model=ResponseModel,
    status_code=status.HTTP_201_CREATED,
    summary="一键生成客户追加费用单(VO)",
)
def create_variation_order(
    ecn_id: int,
    req: Optional[VariationOrderCreate] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    req = req or VariationOrderCreate()
    try:
        result = _service(db).create_vo_from_assessment(
            ecn_id,
            user_id=current_user.id,
            assessment_id=req.assessment_id,
            responsibility=req.responsibility,
            customer_contact=req.customer_contact,
            remark=req.remark,
        )
        return ResponseModel(code=201, message="客户追加费用单已生成", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/variation-orders",
    response_model=ResponseModel,
    summary="VO 列表",
)
def list_variation_orders(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        items = _service(db).list_vos(ecn_id)
        return ResponseModel(code=200, message="ok", data={"items": items})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/ecns/variation-orders/{vo_id}",
    response_model=ResponseModel,
    summary="VO 详情",
)
def get_variation_order(
    vo_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        result = _service(db).get_vo(vo_id)
        return ResponseModel(code=200, message="ok", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/ecns/variation-orders/{vo_id}/transition",
    response_model=ResponseModel,
    summary="VO 状态流转（含客户签字回写合同）",
)
def transition_variation_order(
    vo_id: int,
    req: VariationOrderTransition,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    try:
        result = _service(db).transition_vo(
            vo_id,
            to_status=req.status,
            user_id=current_user.id,
            remark=req.remark,
            rejection_reason=req.rejection_reason,
            customer_contact=req.customer_contact,
        )
        return ResponseModel(code=200, message="VO状态已更新", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/ecns/variation-orders/{vo_id}/audit-logs",
    response_model=ResponseModel,
    summary="VO 审计轨迹",
)
def list_vo_audit_logs(
    vo_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        items = _service(db).list_audit_logs(vo_id)
        return ResponseModel(code=200, message="ok", data={"items": items})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
