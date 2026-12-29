# -*- coding: utf-8 -*-
"""
毛利率预警管理 API

提供配置 CRUD、毛利率检查、特批记录与审批、统计概览。
前缀：/sales/margin-alerts
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, joinedload

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.sales import MarginAlertRecord
from app.models.user import User
from app.services.sales.margin_alert_service import MarginAlertService
from app.services.sales.operation_log_service import SalesOperationLogService
from app.models.sales.operation_log import SalesEntityType, SalesOperationType

router = APIRouter(prefix="/margin-alerts", tags=["sales-margin-alerts"])


# ==================== Schema ====================


class MarginAlertConfigCreate(BaseModel):
    name: str = Field(..., description="配置名称")
    code: str = Field(..., description="配置编码")
    description: Optional[str] = None
    customer_level: Optional[str] = Field(None, description="客户等级（A/B/C/D）")
    project_type: Optional[str] = None
    industry: Optional[str] = None
    standard_margin: float = Field(25.0, description="标准毛利率(%)")
    warning_margin: float = Field(20.0, description="警告阈值(%)")
    alert_margin: float = Field(15.0, description="警报阈值(%)")
    minimum_margin: float = Field(10.0, description="最低毛利率(%)")
    is_default: bool = False


class MarginAlertConfigUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    standard_margin: Optional[float] = None
    warning_margin: Optional[float] = None
    alert_margin: Optional[float] = None
    minimum_margin: Optional[float] = None
    is_active: Optional[bool] = None
    is_default: Optional[bool] = None


class MarginAlertConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: Optional[str] = None
    customer_level: Optional[str] = None
    project_type: Optional[str] = None
    industry: Optional[str] = None
    standard_margin: float
    warning_margin: float
    alert_margin: float
    minimum_margin: float
    is_active: bool
    is_default: bool


class MarginCheckResponse(BaseModel):
    quote_id: int
    quote_version_id: Optional[int] = None
    total_price: Optional[float] = None
    total_cost: Optional[float] = None
    gross_margin: Optional[float] = None
    alert_level: Optional[str] = None
    alert_required: bool
    below_minimum: Optional[bool] = None
    thresholds: Optional[dict] = None
    message: Optional[str] = None


class CreateAlertRecordRequest(BaseModel):
    quote_id: Optional[int] = Field(None, description="报价ID")
    justification: str = Field(..., min_length=2, description="战略/商务理由")
    quote_version_id: Optional[int] = None


class MarginAlertRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quote_id: int
    quote_version_id: Optional[int] = None
    alert_level: str
    gross_margin: float
    margin_gap: Optional[float] = None
    status: str
    justification: Optional[str] = None
    requested_at: Optional[datetime] = None
    approval_comment: Optional[str] = None
    approved_at: Optional[datetime] = None
    quote: Optional[dict] = None
    customer: Optional[dict] = None
    requester: Optional[dict] = None
    approver: Optional[dict] = None


class ApproveRequest(BaseModel):
    comment: str = Field(..., description="审批意见")
    valid_days: int = Field(30, ge=1, le=365, description="有效天数")


class RejectRequest(BaseModel):
    comment: str = Field(..., description="驳回原因")


class StatisticsResponse(BaseModel):
    pending_count: int
    approved_count: int
    rejected_count: int
    avg_margin_gap: float


def _service(db: Session, user: User) -> MarginAlertService:
    return MarginAlertService(db, tenant_id=getattr(user, "tenant_id", None))


def _config_response(config) -> MarginAlertConfigResponse:
    return MarginAlertConfigResponse(
        id=config.id,
        name=config.name,
        code=config.code,
        description=config.description,
        customer_level=config.customer_level,
        project_type=config.project_type,
        industry=config.industry,
        standard_margin=float(config.standard_margin or 0),
        warning_margin=float(config.warning_margin or 0),
        alert_margin=float(config.alert_margin or 0),
        minimum_margin=float(config.minimum_margin or 0),
        is_active=bool(config.is_active),
        is_default=bool(config.is_default),
    )


def _record_response(record: MarginAlertRecord) -> MarginAlertRecordResponse:
    quote = getattr(record, "quote", None)
    customer = getattr(record, "customer", None)
    requester = getattr(record, "requester", None)
    approver = getattr(record, "approver", None)
    return MarginAlertRecordResponse(
        id=record.id,
        quote_id=record.quote_id,
        quote_version_id=record.quote_version_id,
        alert_level=record.alert_level,
        gross_margin=float(record.gross_margin or 0),
        margin_gap=float(record.margin_gap or 0) if record.margin_gap is not None else None,
        status=record.status,
        justification=record.justification,
        requested_at=record.requested_at,
        approval_comment=record.approval_comment,
        approved_at=record.approved_at,
        quote={"id": quote.id, "code": getattr(quote, "quote_code", None)}
        if quote
        else None,
        customer={"id": customer.id, "name": getattr(customer, "name", None)}
        if customer
        else None,
        requester={
            "id": requester.id,
            "name": getattr(requester, "real_name", None)
            or getattr(requester, "username", None),
        }
        if requester
        else None,
        approver={
            "id": approver.id,
            "name": getattr(approver, "real_name", None)
            or getattr(approver, "username", None),
        }
        if approver
        else None,
    )


def _load_record(db: Session, record_id: int, tenant_id: Optional[int]) -> MarginAlertRecord:
    query = (
        db.query(MarginAlertRecord)
        .options(
            joinedload(MarginAlertRecord.quote),
            joinedload(MarginAlertRecord.customer),
            joinedload(MarginAlertRecord.requester),
            joinedload(MarginAlertRecord.approver),
        )
        .filter(MarginAlertRecord.id == record_id)
    )
    if tenant_id is not None:
        query = query.filter(MarginAlertRecord.tenant_id == tenant_id)
    record = query.first()
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    return record


# ==================== 配置管理 ====================


@router.get("/configs", summary="获取预警配置列表")
def list_configs(
    is_active: Optional[bool] = Query(None, description="是否启用"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    configs = _service(db, current_user).list_configs(is_active=is_active)
    items = [_config_response(c) for c in configs]
    return {"items": items, "data": items, "total": len(items)}


@router.post(
    "/configs",
    status_code=status.HTTP_201_CREATED,
    summary="创建预警配置",
)
def create_config(
    data: MarginAlertConfigCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:config")),
) -> Any:
    service = _service(db, current_user)
    config = service.create_config(
        name=data.name,
        code=data.code,
        created_by=current_user.id,
        customer_level=data.customer_level,
        project_type=data.project_type,
        industry=data.industry,
        standard_margin=data.standard_margin,
        warning_margin=data.warning_margin,
        alert_margin=data.alert_margin,
        minimum_margin=data.minimum_margin,
        is_default=data.is_default,
        description=data.description,
    )
    return _config_response(config)


@router.get("/configs/{config_id}", summary="获取配置详情")
def get_config(
    config_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    config = _service(db, current_user).get_config(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="配置不存在")
    return _config_response(config)


@router.put("/configs/{config_id}", summary="更新配置")
def update_config(
    config_id: int,
    data: MarginAlertConfigUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:config")),
) -> Any:
    service = _service(db, current_user)
    try:
        before = service.get_config(config_id)
        if not before:
            raise ValueError(f"配置不存在: {config_id}")
        old_value = {
            "name": before.name,
            "standard_margin": float(before.standard_margin or 0),
            "warning_margin": float(before.warning_margin or 0),
            "alert_margin": float(before.alert_margin or 0),
            "minimum_margin": float(before.minimum_margin or 0),
            "is_active": before.is_active,
        }
        config = service.update_config(
            config_id, **data.model_dump(exclude_unset=True)
        )
        new_value = {
            "name": config.name,
            "standard_margin": float(config.standard_margin or 0),
            "warning_margin": float(config.warning_margin or 0),
            "alert_margin": float(config.alert_margin or 0),
            "minimum_margin": float(config.minimum_margin or 0),
            "is_active": config.is_active,
        }
        SalesOperationLogService.log_operation(
            db,
            entity_type=SalesEntityType.MARGIN_ALERT_CONFIG,
            entity_id=config.id,
            operation_type=SalesOperationType.UPDATE,
            operator=current_user,
            old_value=old_value,
            new_value=new_value,
            operation_desc="更新毛利率预警配置",
            changed_fields=[
                k for k in new_value if old_value.get(k) != new_value.get(k)
            ],
        )
        return _config_response(config)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete(
    "/configs/{config_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="删除配置",
)
def delete_config(
    config_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:config")),
) -> Response:
    service = _service(db, current_user)
    try:
        config = service.soft_delete_config(config_id)
        SalesOperationLogService.log_operation(
            db,
            entity_type=SalesEntityType.MARGIN_ALERT_CONFIG,
            entity_id=config.id,
            operation_type=SalesOperationType.DELETE,
            operator=current_user,
            old_value={"is_active": True, "code": config.code},
            new_value={"is_active": False, "code": config.code},
            operation_desc="软删除毛利率预警配置",
            changed_fields=["is_active"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ==================== 毛利率检查 ====================


@router.get("/check/{quote_id}", summary="检查报价毛利率")
def check_margin(
    quote_id: int,
    version_id: Optional[int] = Query(None, description="报价版本ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    try:
        result = _service(db, current_user).check_margin_alert(quote_id, version_id)
        return MarginCheckResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== 预警记录 ====================


@router.get("/records", summary="获取预警记录列表")
def list_records(
    status_filter: Optional[str] = Query(None, alias="status", description="状态筛选"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    records, total = _service(db, current_user).list_records(
        status=status_filter,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    # 补关联展示字段
    ids = [r.id for r in records]
    if ids:
        loaded = (
            db.query(MarginAlertRecord)
            .options(
                joinedload(MarginAlertRecord.quote),
                joinedload(MarginAlertRecord.customer),
                joinedload(MarginAlertRecord.requester),
                joinedload(MarginAlertRecord.approver),
            )
            .filter(MarginAlertRecord.id.in_(ids))
            .all()
        )
        by_id = {r.id: r for r in loaded}
        records = [by_id.get(i, r) for i, r in zip(ids, records)]
    items = [_record_response(r) for r in records]
    return pagination.to_response(items, total)


@router.post(
    "/records",
    status_code=status.HTTP_201_CREATED,
    summary="创建预警记录",
)
def create_record(
    data: CreateAlertRecordRequest,
    quote_id: Optional[int] = Query(None, description="报价ID（兼容旧客户端）"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:request")),
) -> Any:
    resolved_quote_id = data.quote_id or quote_id
    if not resolved_quote_id:
        raise HTTPException(status_code=400, detail="缺少 quote_id")
    try:
        record = _service(db, current_user).create_alert_record(
            quote_id=resolved_quote_id,
            requested_by=current_user.id,
            justification=data.justification,
            quote_version_id=data.quote_version_id,
        )
        return _record_response(
            _load_record(db, record.id, getattr(current_user, "tenant_id", None))
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/records/{record_id}", summary="获取预警记录详情")
def get_record(
    record_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    return _record_response(
        _load_record(db, record_id, getattr(current_user, "tenant_id", None))
    )


@router.get("/pending", summary="获取待审批列表")
def list_pending(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    records = _service(db, current_user).list_pending_alerts()
    ids = [r.id for r in records]
    if ids:
        loaded = (
            db.query(MarginAlertRecord)
            .options(
                joinedload(MarginAlertRecord.quote),
                joinedload(MarginAlertRecord.customer),
                joinedload(MarginAlertRecord.requester),
                joinedload(MarginAlertRecord.approver),
            )
            .filter(MarginAlertRecord.id.in_(ids))
            .all()
        )
        by_id = {r.id: r for r in loaded}
        records = [by_id[i] for i in ids if i in by_id]
    items = [_record_response(r) for r in records]
    return {"items": items, "data": items, "total": len(items)}


@router.post("/records/{record_id}/approve", summary="审批通过")
def approve_record(
    record_id: int,
    data: ApproveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:approve")),
) -> Any:
    try:
        _service(db, current_user).approve_alert(
            record_id=record_id,
            approved_by=current_user.id,
            comment=data.comment,
            valid_days=data.valid_days,
        )
        return _record_response(
            _load_record(db, record_id, getattr(current_user, "tenant_id", None))
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/records/{record_id}/reject", summary="驳回")
def reject_record(
    record_id: int,
    data: RejectRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:approve")),
) -> Any:
    try:
        _service(db, current_user).reject_alert(
            record_id=record_id,
            rejected_by=current_user.id,
            comment=data.comment,
        )
        return _record_response(
            _load_record(db, record_id, getattr(current_user, "tenant_id", None))
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history/{quote_id}", summary="获取报价预警历史")
def get_quote_history(
    quote_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    records = _service(db, current_user).get_quote_alert_history(quote_id)
    items = [_record_response(r) for r in records]
    return {"items": items, "data": items, "total": len(items)}


@router.get("/statistics", summary="获取预警统计")
def get_statistics(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("margin_alert:read")),
) -> Any:
    return StatisticsResponse(**_service(db, current_user).get_statistics())
