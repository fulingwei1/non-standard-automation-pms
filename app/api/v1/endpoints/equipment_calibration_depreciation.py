# -*- coding: utf-8 -*-
"""设备校准与研发/生产折旧分摊 API。"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.equipment_calibration_depreciation import CalibrationAsset
from app.models.user import User
from app.schemas.equipment_calibration_depreciation import (
    AllocationGenerateRequest,
    AllocationLineOut,
    AllocationOut,
    AssetCreate,
    AssetOut,
    AssetUpdate,
    AuditLogOut,
    CertificateUpload,
    MachineHourCreate,
    MachineHourOut,
    PreUseCheckRequest,
    PreUseCheckResult,
)
from app.services.equipment_calibration_depreciation import (
    CalibrationService,
    DepreciationService,
    MachineHourService,
)

router = APIRouter(
    prefix="/equipment-calibration-depreciation",
    tags=["设备校准与研发折旧分摊"],
)


def _tid(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(400, "当前用户缺少租户上下文")
    return int(user.tenant_id)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/assets", response_model=dict)
def list_assets(
    keyword: Optional[str] = Query(None, max_length=100),
    status: Optional[str] = Query(None),
    ownership_type: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    """仪器台账列表（含校准红黄绿灯状态刷新）。"""
    svc = CalibrationService(db, _tid(current_user))
    # 先刷新状态，再走标准分页/关键词过滤
    svc.refresh_all(actor_id=current_user.id)
    q = db.query(CalibrationAsset).filter(
        CalibrationAsset.tenant_id == _tid(current_user),
        CalibrationAsset.is_active.is_(True),
    )
    if status:
        q = q.filter(CalibrationAsset.status == status)
    if ownership_type:
        q = q.filter(CalibrationAsset.ownership_type == ownership_type)
    q = apply_keyword_filter(q, CalibrationAsset, keyword, ["asset_no", "name"])
    total = q.count()
    rows = apply_pagination(
        q.order_by(CalibrationAsset.asset_no.asc()),
        pagination.offset,
        pagination.limit,
    ).all()
    db.commit()
    return pagination.to_response([AssetOut.model_validate(r).model_dump() for r in rows], total)


@router.post("/assets", response_model=AssetOut)
def create_asset(
    body: AssetCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:write")),
):
    svc = CalibrationService(db, _tid(current_user))
    asset = _call(svc.create_asset, body.model_dump(), current_user.id)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/assets/{asset_id}", response_model=AssetOut)
def get_asset(
    asset_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    svc = CalibrationService(db, _tid(current_user))
    asset = _call(svc.get_asset, asset_id)
    svc.refresh_status(asset, actor_id=current_user.id)
    db.commit()
    db.refresh(asset)
    return asset


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: int,
    body: AssetUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:write")),
):
    svc = CalibrationService(db, _tid(current_user))
    asset = _call(
        svc.update_asset,
        asset_id,
        body.model_dump(exclude_unset=True),
        current_user.id,
    )
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/assets/{asset_id}/pre-use-check", response_model=PreUseCheckResult)
def pre_use_check(
    asset_id: int,
    body: PreUseCheckRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    """使用前校验接口：过期仪器硬拦截。"""
    svc = CalibrationService(db, _tid(current_user))
    result = _call(
        svc.pre_use_check,
        asset_id,
        actor_id=current_user.id,
        purpose=body.purpose,
    )
    db.commit()
    if not result["allowed"]:
        raise HTTPException(status_code=409, detail=result)
    return result


@router.post("/assets/{asset_id}/certificates", response_model=AssetOut)
def upload_certificate(
    asset_id: int,
    body: CertificateUpload,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:write")),
):
    """上传校准证书并复检恢复可用。"""
    svc = CalibrationService(db, _tid(current_user))
    asset = _call(svc.upload_certificate, asset_id, body.model_dump(), current_user.id)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/assets/{asset_id}/audit-logs", response_model=List[AuditLogOut])
def list_audit_logs(
    asset_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    svc = CalibrationService(db, _tid(current_user))
    return _call(svc.list_audit_logs, asset_id)


@router.post("/machine-hours", response_model=MachineHourOut)
def create_machine_hour(
    body: MachineHourCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:write")),
):
    svc = MachineHourService(db, _tid(current_user))
    row = _call(svc.register, body.model_dump(), current_user.id)
    db.commit()
    db.refresh(row)
    return row


@router.get("/machine-hours", response_model=dict)
def list_machine_hours(
    period: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    asset_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    svc = MachineHourService(db, _tid(current_user))
    rows = svc.list_hours(period=period, asset_id=asset_id)
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response(
        [MachineHourOut.model_validate(r).model_dump() for r in page_rows],
        total,
    )


@router.post("/depreciation/generate", response_model=List[AllocationOut])
def generate_depreciation(
    body: AllocationGenerateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:write")),
):
    svc = DepreciationService(db, _tid(current_user))
    headers = _call(
        svc.generate_period,
        body.period,
        current_user.id,
        asset_ids=body.asset_ids,
    )
    db.commit()
    return [_allocation_out(db, h) for h in headers]


@router.get("/depreciation/{period}", response_model=List[AllocationOut])
def list_depreciation(
    period: str,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:read")),
):
    svc = DepreciationService(db, _tid(current_user))
    headers = svc.list_period(period)
    return [_allocation_out(db, h) for h in headers]


@router.get("/depreciation/{period}/export.csv")
def export_depreciation_csv(
    period: str,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("equipment_calibration:export")),
):
    """导出 IPO 核查月度折旧分摊 CSV。"""
    svc = DepreciationService(db, _tid(current_user))
    content = svc.export_csv(period)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="depreciation_{period}.csv"'
        },
    )


def _allocation_out(db: Session, header) -> AllocationOut:
    db.refresh(header)
    lines = [
        AllocationLineOut.model_validate(line)
        for line in sorted(header.lines, key=lambda x: x.id)
    ]
    data = AllocationOut.model_validate(header).model_dump()
    data["lines"] = [line.model_dump() for line in lines]
    return AllocationOut(**data)
