# -*- coding: utf-8 -*-
"""
ECN 成本/交期/呆滞料联动影响评估 API

端点：
  POST /ecns/{ecn_id}/linked-impact/assess       — 一键触发影响测算
  GET  /ecns/{ecn_id}/linked-impact               — 获取最近一次评估
  GET  /ecns/{ecn_id}/linked-impact/export        — 导出变更影响评估单
  POST /ecns/{ecn_id}/linked-impact/sync-milestones — 审批后同步里程碑
  GET  /ecns/{ecn_id}/customer-visas              — 客户签证列表
  POST /ecns/{ecn_id}/customer-visas              — 创建客户签证
  PUT  /ecns/customer-visas/{visa_id}             — 更新客户签证
"""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.ecn_linked_impact import (
    CustomerVisaCreate,
    CustomerVisaUpdate,
    LinkedImpactAssessRequest,
    MilestoneSyncRequest,
)
from app.services.ecn.ecn_linked_impact_service import EcnLinkedImpactService

router = APIRouter()


def _service(db: Session) -> EcnLinkedImpactService:
    return EcnLinkedImpactService(db)


@router.post(
    "/ecns/{ecn_id}/linked-impact/assess",
    response_model=ResponseModel,
    summary="一键触发ECN联动影响测算",
)
def assess_linked_impact(
    ecn_id: int,
    req: Optional[LinkedImpactAssessRequest] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    req = req or LinkedImpactAssessRequest()
    try:
        result = _service(db).assess(
            ecn_id,
            user_id=current_user.id,
            change_origin=req.change_origin,
            responsibility_party=req.responsibility_party,
            claimable_to_customer=req.claimable_to_customer,
            rework_hours=req.rework_hours,
            rework_hourly_rate=req.rework_hourly_rate,
            schedule_impact_days=req.schedule_impact_days,
            cost_threshold=req.cost_threshold,
            schedule_threshold_days=req.schedule_threshold_days,
            persist=req.persist,
        )
        return ResponseModel(code=200, message="联动影响测算完成", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/linked-impact",
    response_model=ResponseModel,
    summary="获取最近一次联动影响评估",
)
def get_linked_impact(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        result = _service(db).get_latest_assessment(ecn_id)
        return ResponseModel(
            code=200,
            message="ok" if result else "尚未评估",
            data=result,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/linked-impact/export",
    response_model=ResponseModel,
    summary="导出ECN变更影响评估单",
)
def export_linked_impact(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        result = _service(db).export_assessment_report(ecn_id)
        return ResponseModel(code=200, message="导出成功", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/ecns/{ecn_id}/linked-impact/sync-milestones",
    response_model=ResponseModel,
    summary="审批通过后同步更新里程碑计划",
)
def sync_milestones(
    ecn_id: int,
    req: Optional[MilestoneSyncRequest] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    req = req or MilestoneSyncRequest()
    try:
        result = _service(db).sync_milestones(
            ecn_id,
            user_id=current_user.id,
            assessment_id=req.assessment_id,
            apply=req.apply,
        )
        return ResponseModel(code=200, message="里程碑同步完成", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/customer-visas",
    response_model=ResponseModel,
    summary="客户签证列表",
)
def list_customer_visas(
    ecn_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:read")),
) -> Any:
    try:
        items = _service(db).list_customer_visas(ecn_id)
        return ResponseModel(code=200, message="ok", data={"items": items})
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/ecns/{ecn_id}/customer-visas",
    response_model=ResponseModel,
    status_code=status.HTTP_201_CREATED,
    summary="创建客户签证记录",
)
def create_customer_visa(
    ecn_id: int,
    req: CustomerVisaCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    try:
        result = _service(db).create_customer_visa(
            ecn_id,
            user_id=current_user.id,
            visa_amount=float(req.visa_amount or 0),
            customer_contact=req.customer_contact,
            written_confirmation_ref=req.written_confirmation_ref,
            confirmation_note=req.confirmation_note,
            assessment_id=req.assessment_id,
            visa_no=req.visa_no,
            status=req.status,
        )
        return ResponseModel(code=201, message="客户签证已创建", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put(
    "/ecns/customer-visas/{visa_id}",
    response_model=ResponseModel,
    summary="更新客户签证状态/金额",
)
def update_customer_visa(
    visa_id: int,
    req: CustomerVisaUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:update")),
) -> Any:
    try:
        result = _service(db).update_customer_visa(
            visa_id,
            status=req.status,
            visa_amount=float(req.visa_amount) if req.visa_amount is not None else None,
            customer_contact=req.customer_contact,
            written_confirmation_ref=req.written_confirmation_ref,
            confirmation_note=req.confirmation_note,
            rejection_reason=req.rejection_reason,
            signed_date=req.signed_date,
        )
        return ResponseModel(code=200, message="客户签证已更新", data=result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
