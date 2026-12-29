# -*- coding: utf-8 -*-
"""长交期锁货、齐套就绪与缺料处置 API（挂接同一 /long-lead-kit 前缀）。"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.long_lead_kit import (
    DispositionCreate,
    DispositionDecide,
    DispositionResponse,
    EarlyLockCreate,
    EarlyLockResponse,
    EarlyLockStatusUpdate,
)
from app.services.long_lead_kit import LongLeadKitService

router = APIRouter(prefix="/long-lead-kit", tags=["长交期齐套红绿灯"])


def _tenant_id(user: User) -> Optional[int]:
    return getattr(user, "tenant_id", None)


def _service(db: Session, user: User) -> LongLeadKitService:
    return LongLeadKitService(db, tenant_id=_tenant_id(user))


@router.get(
    "/projects/{project_id}/kit-readiness",
    response_model=ResponseModel,
    summary="工站/整机齐套率与 T-14/T-7 倒排预警",
)
def get_kit_readiness(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    data = svc.kit_readiness(project_id, tenant_id=_tenant_id(current_user))
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/early-locks",
    response_model=ResponseModel,
    summary="发起提前请购/锁货",
)
def create_early_lock(
    body: EarlyLockCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    lock = svc.create_early_lock(
        project_id=body.project_id,
        material_id=body.material_id,
        quantity=body.quantity,
        workstation_code=body.workstation_code,
        target_date=body.target_date,
        eta=body.eta,
        bom_item_id=body.bom_item_id,
        purchase_request_id=body.purchase_request_id,
        purchase_order_id=body.purchase_order_id,
        lock_status=body.lock_status,
        remark=body.remark,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="锁货记录已创建",
        data=EarlyLockResponse.model_validate(lock).model_dump(),
    )


@router.get("/early-locks", response_model=ResponseModel, summary="锁货列表")
def list_early_locks(
    project_id: Optional[int] = Query(None),
    material_id: Optional[int] = Query(None),
    lock_status: Optional[str] = Query(None),
    workstation_code: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    rows = svc.list_early_locks(
        project_id=project_id,
        material_id=material_id,
        lock_status=lock_status,
        workstation_code=workstation_code,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="ok",
        data=[EarlyLockResponse.model_validate(x).model_dump() for x in rows],
    )


@router.patch(
    "/early-locks/{lock_id}/status",
    response_model=ResponseModel,
    summary="更新锁货状态",
)
def update_early_lock_status(
    lock_id: int,
    body: EarlyLockStatusUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    lock = svc.update_early_lock_status(
        lock_id,
        lock_status=body.lock_status,
        eta=body.eta,
        purchase_order_id=body.purchase_order_id,
        purchase_request_id=body.purchase_request_id,
        remark=body.remark,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="锁货状态已更新",
        data=EarlyLockResponse.model_validate(lock).model_dump(),
    )


@router.post(
    "/early-locks/{lock_id}/sync-purchase",
    response_model=ResponseModel,
    summary="联动采购订单刷新 ETA/状态",
)
def sync_early_lock(
    lock_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    lock = svc.sync_early_lock(lock_id, tenant_id=_tenant_id(current_user))
    return ResponseModel(
        code=200,
        message="已同步采购 ETA",
        data=EarlyLockResponse.model_validate(lock).model_dump(),
    )


@router.post(
    "/dispositions",
    response_model=ResponseModel,
    summary="发起替代料评审或紧急加急审批",
)
def create_disposition(
    body: DispositionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    disp = svc.create_disposition(
        disposition_type=body.disposition_type,
        project_id=body.project_id,
        material_id=body.material_id,
        bottleneck_item_id=body.bottleneck_item_id,
        bom_item_id=body.bom_item_id,
        workstation_code=body.workstation_code,
        traffic_light=body.traffic_light,
        alternative_material_id=body.alternative_material_id,
        alternative_material_code=body.alternative_material_code,
        alternative_material_name=body.alternative_material_name,
        tech_impact=body.tech_impact,
        expedite_method=body.expedite_method,
        expedite_fee=body.expedite_fee,
        new_eta=body.new_eta,
        reason=body.reason,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="处置单已提交",
        data=DispositionResponse.model_validate(disp).model_dump(),
    )


@router.get("/dispositions", response_model=ResponseModel, summary="处置单列表")
def list_dispositions(
    project_id: Optional[int] = Query(None),
    disposition_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    rows = svc.list_dispositions(
        project_id=project_id,
        disposition_type=disposition_type,
        status_filter=status_filter,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="ok",
        data=[DispositionResponse.model_validate(x).model_dump() for x in rows],
    )


@router.post(
    "/dispositions/{disposition_id}/decide",
    response_model=ResponseModel,
    summary="审批替代料/加急处置（通过后回写需求或 ETA）",
)
def decide_disposition(
    disposition_id: int,
    body: DispositionDecide,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:approve")),
) -> Any:
    svc = _service(db, current_user)
    disp = svc.decide_disposition(
        disposition_id,
        approve=body.approve,
        comment=body.comment,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="已通过" if body.approve else "已驳回",
        data=DispositionResponse.model_validate(disp).model_dump(),
    )
