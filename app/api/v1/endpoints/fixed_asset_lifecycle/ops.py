# -*- coding: utf-8 -*-
"""月度折旧 / 盘点 / 处置 / 样机转换 / 审计路由。"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.v1.endpoints.fixed_asset_lifecycle.common import (
    ApproveUser,
    Database,
    ExportUser,
    ReadUser,
    WriteUser,
    call,
    scope,
    tenant_id,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.fixed_asset_lifecycle import (
    FixedAssetDepreciationRun,
    FixedAssetDisposal,
    FixedAssetInventory,
    PrototypeAssetConversion,
)
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fixed_asset_lifecycle import (
    AuditScanResponse,
    ConversionCreate,
    ConversionDecision,
    ConversionResponse,
    DashboardSummaryResponse,
    DepreciationLineResponse,
    DepreciationRunRequest,
    DepreciationRunResponse,
    DisposalCreate,
    DisposalDecision,
    DisposalResponse,
    InventoryCreate,
    InventoryLineCreate,
    InventoryLineResponse,
    InventoryResponse,
)
from app.services import fixed_asset_lifecycle_service as fal

router = APIRouter(
    dependencies=[Depends(security.require_permission("fixed_asset_lifecycle:read"))]
)


@router.get("/summary", response_model=ResponseModel[DashboardSummaryResponse])
def get_summary(db: Session = Database, current_user: User = ReadUser):
    return ResponseModel(
        code=200, message="ok", data=fal.audit.get_summary(db, scope(current_user))
    )


@router.get("/audit/scan", response_model=ResponseModel[AuditScanResponse])
def audit_scan(db: Session = Database, current_user: User = ReadUser):
    return ResponseModel(
        code=200, message="ok", data=fal.audit.scan_audit(db, scope(current_user))
    )


@router.get("/audit/export")
def audit_export(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Database,
    current_user: User = ExportUser,
):
    content, media_type, filename = fal.audit.export_audit(
        db, scope(current_user), fmt=fmt
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/depreciation-runs", response_model=ResponseModel)
def list_depreciation_runs(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.depreciation.list_runs(db, scope(current_user))
    total = query.count()
    rows = apply_pagination(
        query.order_by(FixedAssetDepreciationRun.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [DepreciationRunResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/depreciation-runs", response_model=ResponseModel[DepreciationRunResponse])
def create_depreciation_run(
    payload: DepreciationRunRequest,
    db: Session = Database,
    current_user: User = WriteUser,
):
    run = call(
        fal.depreciation.run_monthly_depreciation,
        db,
        tenant_id(current_user),
        current_user.id,
        payload.period,
    )
    run, lines = fal.depreciation.get_run_with_lines(db, scope(current_user), run.id)
    data = DepreciationRunResponse.model_validate(run)
    data.lines = [DepreciationLineResponse.model_validate(x) for x in lines]
    return ResponseModel(code=200, message="created", data=data)


@router.get(
    "/depreciation-runs/{run_id}",
    response_model=ResponseModel[DepreciationRunResponse],
)
def get_depreciation_run(
    run_id: int, db: Session = Database, current_user: User = ReadUser
):
    run, lines = call(
        fal.depreciation.get_run_with_lines, db, scope(current_user), run_id
    )
    data = DepreciationRunResponse.model_validate(run)
    data.lines = [DepreciationLineResponse.model_validate(x) for x in lines]
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/depreciation-runs/{run_id}/post",
    response_model=ResponseModel[DepreciationRunResponse],
)
def post_depreciation_run(
    run_id: int, db: Session = Database, current_user: User = ApproveUser
):
    run = call(fal.depreciation.post_depreciation_run, db, scope(current_user), run_id)
    return ResponseModel(
        code=200, message="posted", data=DepreciationRunResponse.model_validate(run)
    )


@router.get("/inventories", response_model=ResponseModel)
def list_inventories(
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.inventory.list_inventories(db, scope(current_user))
    query = apply_keyword_filter(
        query, FixedAssetInventory, keyword, ["inventory_no", "title"]
    )
    total = query.count()
    rows = apply_pagination(
        query.order_by(FixedAssetInventory.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [InventoryResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/inventories", response_model=ResponseModel[InventoryResponse])
def create_inventory(
    payload: InventoryCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(
        fal.inventory.create_inventory,
        db,
        tenant_id(current_user),
        current_user.id,
        payload,
    )
    return ResponseModel(
        code=200, message="created", data=InventoryResponse.model_validate(row)
    )


@router.post(
    "/inventories/{inventory_id}/lines",
    response_model=ResponseModel[InventoryResponse],
)
def add_inventory_lines(
    inventory_id: int,
    lines: List[InventoryLineCreate],
    db: Session = Database,
    current_user: User = WriteUser,
):
    inv = call(fal.inventory.get_inventory, db, scope(current_user), inventory_id)
    inv = call(fal.inventory.add_lines, db, inv, lines)
    data = InventoryResponse.model_validate(inv)
    data.lines = [
        InventoryLineResponse.model_validate(x)
        for x in fal.inventory.list_lines(db, inv.id)
    ]
    return ResponseModel(code=200, message="updated", data=data)


@router.post(
    "/inventories/{inventory_id}/submit",
    response_model=ResponseModel[InventoryResponse],
)
def submit_inventory(
    inventory_id: int, db: Session = Database, current_user: User = WriteUser
):
    inv = call(fal.inventory.get_inventory, db, scope(current_user), inventory_id)
    inv = call(fal.inventory.submit_inventory, db, inv)
    return ResponseModel(
        code=200, message="submitted", data=InventoryResponse.model_validate(inv)
    )


@router.get("/disposals", response_model=ResponseModel)
def list_disposals(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.disposal.list_disposals(db, scope(current_user))
    total = query.count()
    rows = apply_pagination(
        query.order_by(FixedAssetDisposal.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [DisposalResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/disposals", response_model=ResponseModel[DisposalResponse])
def create_disposal(
    payload: DisposalCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(
        fal.disposal.create_disposal, db, tenant_id(current_user), current_user.id, payload
    )
    return ResponseModel(
        code=200, message="created", data=DisposalResponse.model_validate(row)
    )


@router.post(
    "/disposals/{disposal_id}/decide",
    response_model=ResponseModel[DisposalResponse],
)
def decide_disposal(
    disposal_id: int,
    payload: DisposalDecision,
    db: Session = Database,
    current_user: User = ApproveUser,
):
    row = call(fal.disposal.get_disposal, db, scope(current_user), disposal_id)
    row = call(fal.disposal.decide_disposal, db, row, current_user.id, payload.approved)
    return ResponseModel(
        code=200, message="decided", data=DisposalResponse.model_validate(row)
    )


@router.post(
    "/disposals/{disposal_id}/post",
    response_model=ResponseModel[DisposalResponse],
)
def post_disposal(
    disposal_id: int, db: Session = Database, current_user: User = ApproveUser
):
    row = call(fal.disposal.get_disposal, db, scope(current_user), disposal_id)
    row = call(fal.disposal.post_disposal, db, row)
    return ResponseModel(
        code=200, message="posted", data=DisposalResponse.model_validate(row)
    )


@router.get("/conversions", response_model=ResponseModel)
def list_conversions(
    conversion_path: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.conversion.list_conversions(db, scope(current_user))
    if conversion_path:
        query = query.filter(PrototypeAssetConversion.conversion_path == conversion_path)
    total = query.count()
    rows = apply_pagination(
        query.order_by(PrototypeAssetConversion.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [ConversionResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/conversions", response_model=ResponseModel[ConversionResponse])
def create_conversion(
    payload: ConversionCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(
        fal.conversion.create_conversion,
        db,
        tenant_id(current_user),
        current_user.id,
        payload,
    )
    return ResponseModel(
        code=200, message="created", data=ConversionResponse.model_validate(row)
    )


@router.post(
    "/conversions/{conversion_id}/decide",
    response_model=ResponseModel[ConversionResponse],
)
def decide_conversion(
    conversion_id: int,
    payload: ConversionDecision,
    db: Session = Database,
    current_user: User = ApproveUser,
):
    row = call(fal.conversion.get_conversion, db, scope(current_user), conversion_id)
    row = call(
        fal.conversion.decide_conversion, db, row, current_user.id, payload.approved
    )
    return ResponseModel(
        code=200, message="decided", data=ConversionResponse.model_validate(row)
    )


@router.post(
    "/conversions/{conversion_id}/post",
    response_model=ResponseModel[ConversionResponse],
)
def post_conversion(
    conversion_id: int, db: Session = Database, current_user: User = ApproveUser
):
    row = call(fal.conversion.get_conversion, db, scope(current_user), conversion_id)
    row = call(fal.conversion.post_conversion, db, row)
    return ResponseModel(
        code=200, message="posted", data=ConversionResponse.model_validate(row)
    )
