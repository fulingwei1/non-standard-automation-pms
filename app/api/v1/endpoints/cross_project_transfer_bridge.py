# -*- coding: utf-8 -*-
"""跨项目调拨与退料冲回 API（独立挂载，最小共享路由改动）。"""

import csv
from io import StringIO
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.cross_project_transfer_bridge import (
    CostPairListResponse,
    HoldingResponse,
    HoldingSeedRequest,
    ImpactPreviewRequest,
    ImpactPreviewResponse,
    ReturnCreateRequest,
    ReturnResponse,
    TransferApproveRequest,
    TransferCreateRequest,
    TransferExecuteRequest,
    TransferResponse,
)
from app.services.cross_project_transfer_bridge import holdings, impact, returns, transfer
from app.services.cross_project_transfer_bridge.errors import (
    BridgeError,
    IdempotentReplay,
    InsufficientHoldingError,
)

router = APIRouter(
    prefix="/cross-project-transfers",
    tags=["跨项目调拨与退料冲回"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("inventory-kitting")),
    ],
)


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(status_code=400, detail="当前用户缺少租户上下文")
    return int(user.tenant_id)


def _call(db: Session, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except InsufficientHoldingError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except BridgeError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except IdempotentReplay as exc:
        db.rollback()
        payload = getattr(exc, "payload", None)
        if isinstance(payload, dict) and payload.get("id"):
            return payload
        raise HTTPException(status_code=409, detail="重复请求已忽略") from exc


@router.post("/holdings", response_model=HoldingResponse)
def seed_holding(
    body: HoldingSeedRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:update")),
):
    """登记项目已领/预留物料余额。"""
    tenant_id = _tenant_id(current_user)
    row = _call(
        db,
        holdings.seed_holding,
        tenant_id,
        body.project_id,
        body.material_id,
        body.quantity,
        body.unit_price,
        body.batch_number,
        body.location,
        body.reserved_qty,
        body.isolation_flag,
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("/holdings", response_model=PaginatedResponse)
def list_holdings(
    pagination: PaginationParams = Depends(get_pagination_query),
    project_id: Optional[int] = Query(None),
    material_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    from app.models.cross_project_transfer_bridge import ProjectMaterialHolding

    tenant_id = _tenant_id(current_user)
    query = db.query(ProjectMaterialHolding).filter(
        ProjectMaterialHolding.tenant_id == tenant_id
    )
    if project_id:
        query = query.filter(ProjectMaterialHolding.project_id == project_id)
    if material_id:
        query = query.filter(ProjectMaterialHolding.material_id == material_id)
    total = query.count()
    items = (
        query.order_by(ProjectMaterialHolding.id.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
        .all()
    )
    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post("/impact-preview", response_model=ImpactPreviewResponse)
def impact_preview(
    body: ImpactPreviewRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    holdings.require_tenant_project(db, tenant_id, body.from_project_id)
    return impact.preview_impact(
        db,
        tenant_id,
        body.from_project_id,
        body.material_id,
        body.quantity,
        body.batch_number,
        body.from_location,
    )


@router.get("", response_model=PaginatedResponse)
def list_transfers(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    from_project_id: Optional[int] = Query(None),
    to_project_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    result = transfer.list_transfers(
        db,
        tenant_id,
        offset=pagination.offset,
        limit=pagination.limit,
        status=status,
        from_project_id=from_project_id,
        to_project_id=to_project_id,
        keyword=keyword,
    )
    return PaginatedResponse(
        items=result["items"],
        total=result["total"],
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(result["total"]),
    )


@router.post("", response_model=TransferResponse, status_code=201)
def create_transfer(
    body: TransferCreateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:update")),
):
    tenant_id = _tenant_id(current_user)
    return _call(
        db,
        transfer.create_transfer,
        tenant_id,
        current_user.id,
        from_project_id=body.from_project_id,
        to_project_id=body.to_project_id,
        material_id=body.material_id,
        quantity=body.quantity,
        transfer_reason=body.transfer_reason,
        require_return=body.require_return,
        unit_price=body.unit_price,
        batch_number=body.batch_number,
        from_location=body.from_location,
        to_location=body.to_location,
        idempotency_key=body.idempotency_key,
        remark=body.remark,
    )


@router.get("/cost-pairs", response_model=CostPairListResponse)
def cost_pairs(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    return transfer.list_cost_pairs(
        db,
        tenant_id,
        offset=pagination.offset,
        limit=pagination.limit,
        keyword=keyword,
    )


@router.get("/cost-pairs/export")
def export_cost_pairs(
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    result = transfer.list_cost_pairs(db, tenant_id, offset=0, limit=5000, keyword=keyword)
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "transfer_no",
            "from_project_id",
            "to_project_id",
            "material_code",
            "quantity",
            "unit_price",
            "amount",
            "source_cost_amount",
            "target_cost_amount",
            "status",
        ]
    )
    for row in result["items"]:
        writer.writerow(
            [
                row["transfer_no"],
                row["from_project_id"],
                row["to_project_id"],
                row["material_code"],
                row["quantity"],
                row["unit_price"],
                row["amount"],
                row["source_cost_amount"],
                row["target_cost_amount"],
                row["status"],
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="cross-project-cost-pairs.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/returns", response_model=PaginatedResponse)
def list_return_orders(
    pagination: PaginationParams = Depends(get_pagination_query),
    project_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    result = returns.list_returns(
        db,
        tenant_id,
        offset=pagination.offset,
        limit=pagination.limit,
        project_id=project_id,
        keyword=keyword,
    )
    return PaginatedResponse(
        items=result["items"],
        total=result["total"],
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(result["total"]),
    )


@router.get("/returns/export")
def export_returns(
    project_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    result = returns.list_returns(
        db, tenant_id, offset=0, limit=5000, project_id=project_id, keyword=keyword
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "return_no",
            "project_id",
            "material_code",
            "quantity",
            "unit_price",
            "amount",
            "return_type",
            "to_location",
            "status",
        ]
    )
    for row in result["items"]:
        writer.writerow(
            [
                row["return_no"],
                row["project_id"],
                row["material_code"],
                row["quantity"],
                row["unit_price"],
                row["amount"],
                row["return_type"],
                row["to_location"],
                row["status"],
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="cross-project-returns.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/returns", response_model=ReturnResponse, status_code=201)
def create_return(
    body: ReturnCreateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:update")),
):
    tenant_id = _tenant_id(current_user)
    return _call(
        db,
        returns.create_return,
        tenant_id,
        current_user.id,
        project_id=body.project_id,
        material_id=body.material_id,
        quantity=body.quantity,
        return_type=body.return_type,
        unit_price=body.unit_price,
        batch_number=body.batch_number,
        from_location=body.from_location,
        to_location=body.to_location,
        idempotency_key=body.idempotency_key,
        remark=body.remark,
    )


@router.get("/{transfer_id}", response_model=TransferResponse)
def get_transfer(
    transfer_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:view")),
):
    tenant_id = _tenant_id(current_user)
    return _call(db, transfer.get_transfer, tenant_id, transfer_id)


@router.post("/{transfer_id}/approve", response_model=TransferResponse)
def approve_transfer(
    transfer_id: int,
    body: TransferApproveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:update")),
):
    tenant_id = _tenant_id(current_user)
    return _call(
        db,
        transfer.approve_transfer,
        tenant_id,
        current_user.id,
        transfer_id,
        approved=body.approved,
        approval_note=body.approval_note,
        request_id=body.request_id,
    )


@router.post("/{transfer_id}/execute", response_model=TransferResponse)
def execute_transfer(
    transfer_id: int,
    body: TransferExecuteRequest = TransferExecuteRequest(),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("inventory:update")),
):
    tenant_id = _tenant_id(current_user)
    return _call(
        db,
        transfer.execute_transfer,
        tenant_id,
        current_user.id,
        transfer_id,
        request_id=body.request_id,
        remark=body.remark,
    )
