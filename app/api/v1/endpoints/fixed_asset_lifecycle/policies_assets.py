# -*- coding: utf-8 -*-
"""折旧政策与资产卡片路由。"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.endpoints.fixed_asset_lifecycle.common import (
    ApproveUser,
    Database,
    ReadUser,
    WriteUser,
    call,
    scope,
    tenant_id,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.fixed_asset_lifecycle import FixedAsset, FixedAssetPolicy
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.fixed_asset_lifecycle import (
    FixedAssetApproveDeviation,
    FixedAssetCreate,
    FixedAssetPolicyCreate,
    FixedAssetPolicyResponse,
    FixedAssetPolicyUpdate,
    FixedAssetResponse,
    FixedAssetUpdate,
)
from app.services import fixed_asset_lifecycle_service as fal

router = APIRouter(
    dependencies=[Depends(security.require_permission("fixed_asset_lifecycle:read"))]
)


@router.get("/policies", response_model=ResponseModel)
def list_policies(
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.policy.list_policies(db, scope(current_user))
    query = apply_keyword_filter(
        query, FixedAssetPolicy, keyword, ["policy_code", "asset_category"]
    )
    total = query.count()
    rows = apply_pagination(
        query.order_by(FixedAssetPolicy.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [FixedAssetPolicyResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/policies", response_model=ResponseModel[FixedAssetPolicyResponse])
def create_policy(
    payload: FixedAssetPolicyCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(fal.policy.create_policy, db, tenant_id(current_user), current_user.id, payload)
    return ResponseModel(
        code=200, message="created", data=FixedAssetPolicyResponse.model_validate(row)
    )


@router.patch("/policies/{policy_id}", response_model=ResponseModel[FixedAssetPolicyResponse])
def update_policy(
    policy_id: int,
    payload: FixedAssetPolicyUpdate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    query = db.query(FixedAssetPolicy).filter(FixedAssetPolicy.id == policy_id)
    if not current_user.is_superuser:
        query = query.filter(FixedAssetPolicy.tenant_id == current_user.tenant_id)
    row = query.first()
    if not row:
        raise HTTPException(404, "折旧政策不存在")
    row = call(fal.policy.update_policy, db, row, payload)
    return ResponseModel(
        code=200, message="updated", data=FixedAssetPolicyResponse.model_validate(row)
    )


@router.get("/assets", response_model=ResponseModel)
def list_assets(
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    company_entity: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = fal.asset.list_assets(db, scope(current_user))
    query = apply_keyword_filter(
        query,
        FixedAsset,
        keyword,
        ["asset_code", "asset_name", "qr_code", "custodian", "location"],
    )
    if status:
        query = query.filter(FixedAsset.status == status)
    if company_entity:
        query = query.filter(FixedAsset.company_entity == company_entity)
    total = query.count()
    rows = apply_pagination(
        query.order_by(FixedAsset.id.desc()), pagination.offset, pagination.limit
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data=pagination.to_response(
            [FixedAssetResponse.model_validate(r) for r in rows], total
        ),
    )


@router.post("/assets", response_model=ResponseModel[FixedAssetResponse])
def create_asset(
    payload: FixedAssetCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(fal.asset.create_asset, db, tenant_id(current_user), current_user.id, payload)
    return ResponseModel(
        code=200, message="created", data=FixedAssetResponse.model_validate(row)
    )


@router.patch("/assets/{asset_id}", response_model=ResponseModel[FixedAssetResponse])
def update_asset(
    asset_id: int,
    payload: FixedAssetUpdate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = call(fal.asset.get_asset, db, scope(current_user), asset_id)
    row = call(fal.asset.update_asset, db, row, payload)
    return ResponseModel(
        code=200, message="updated", data=FixedAssetResponse.model_validate(row)
    )


@router.post(
    "/assets/{asset_id}/approve-deviation",
    response_model=ResponseModel[FixedAssetResponse],
)
def approve_deviation(
    asset_id: int,
    payload: FixedAssetApproveDeviation,
    db: Session = Database,
    current_user: User = ApproveUser,
):
    row = call(fal.asset.get_asset, db, scope(current_user), asset_id)
    row = call(fal.asset.approve_deviation, db, row, payload.approved)
    return ResponseModel(
        code=200, message="approved", data=FixedAssetResponse.model_validate(row)
    )
