# -*- coding: utf-8 -*-
"""装箱发运与签收 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.assembly_shipping.deps import shipment_service
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.assembly_shipping import (
    FinanceOverrideRequest,
    PackingItemCreate,
    PackingItemResponse,
    ShipmentArriveRequest,
    ShipmentCreate,
    ShipmentResponse,
    ShipmentShipRequest,
    ShipmentSignRequest,
)
from app.schemas.common import ResponseModel

router = APIRouter(prefix="/shipments", tags=["assembly-shipping"])


@router.get("", response_model=ResponseModel)
def list_shipments(
    project_id: Optional[int] = Query(None),
    machine_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:read")),
):
    svc = shipment_service(db, current_user)
    rows, total = svc.list_shipments(
        project_id=project_id,
        machine_id=machine_id,
        status=status_filter,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(
        data={
            "items": [ShipmentResponse.model_validate(r).model_dump() for r in rows],
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        }
    )


@router.get("/kpi", response_model=ResponseModel)
def shipment_kpi(
    project_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:read")),
):
    return ResponseModel(data=shipment_service(db, current_user).kpi_summary(project_id))


@router.get("/gate-preview/{project_id}", response_model=ResponseModel)
def gate_preview(
    project_id: int,
    shipment_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:read")),
):
    try:
        data = shipment_service(db, current_user).preview_gate(project_id, shipment_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=data)


@router.post("", response_model=ResponseModel, status_code=status.HTTP_201_CREATED)
def create_shipment(
    body: ShipmentCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).create_shipment(body, current_user.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.get("/{shipment_id}", response_model=ResponseModel)
def get_shipment(
    shipment_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:read")),
):
    try:
        row = shipment_service(db, current_user).get_shipment(shipment_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/pass-gate", response_model=ResponseModel)
def pass_gate(
    shipment_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).pass_gate(shipment_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/pack", response_model=ResponseModel)
def mark_packed(
    shipment_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).mark_packed(shipment_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/ship", response_model=ResponseModel)
def ship_order(
    shipment_id: int,
    body: ShipmentShipRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).ship(shipment_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/arrive", response_model=ResponseModel)
def mark_arrived(
    shipment_id: int,
    body: ShipmentArriveRequest = ShipmentArriveRequest(),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).mark_arrived(shipment_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/sign", response_model=ResponseModel)
def customer_sign(
    shipment_id: int,
    body: ShipmentSignRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        row = shipment_service(db, current_user).customer_sign(
            shipment_id, body, current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/finance-override", response_model=ResponseModel)
def finance_override(
    shipment_id: int,
    body: FinanceOverrideRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("production:shipment:approve_override")
    ),
):
    try:
        row = shipment_service(db, current_user).approve_finance_override(
            shipment_id, body, current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=ShipmentResponse.model_validate(row).model_dump())


@router.post("/{shipment_id}/packing-items", response_model=ResponseModel)
def add_packing_item(
    shipment_id: int,
    body: PackingItemCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:write")),
):
    try:
        item = shipment_service(db, current_user).add_packing_item(shipment_id, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ResponseModel(data=PackingItemResponse.model_validate(item).model_dump())


@router.get("/{shipment_id}/packing-export", response_model=ResponseModel)
def export_packing(
    shipment_id: int,
    fmt: str = Query("markdown", pattern="^(markdown|csv)$"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("production:shipment:read")),
):
    try:
        data = shipment_service(db, current_user).export_packing_list(shipment_id, fmt)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResponseModel(data=data)
