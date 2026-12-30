# -*- coding: utf-8 -*-
"""ERP 数据接口及清洗流水线 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.erp_connector import (
    ErpConnectorConfigCreate,
    ErpConnectorConfigUpdate,
    ErpImportRequest,
    ErpMasterMappingUpsert,
)
from app.services.erp_connector.config_service import ErpConnectorConfigService
from app.services.erp_connector.constants import (
    CONNECTOR_LABELS,
    DOCUMENT_LABELS,
    ERROR_LABELS,
    MAPPING_LABELS,
)
from app.services.erp_connector.dashboard_service import ErpConnectorDashboardService
from app.services.erp_connector.mapping_service import ErpMasterMappingService
from app.services.erp_connector.sync_service import ErpSyncService

router = APIRouter(
    prefix="/finance/erp-connector", tags=["finance-erp-connector"]
)


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(400, "当前用户缺少 tenant_id")
    return int(user.tenant_id)


@router.get("/meta", response_model=ResponseModel, summary="连接器元数据枚举")
def get_meta(
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "connector_types": CONNECTOR_LABELS,
            "document_types": DOCUMENT_LABELS,
            "mapping_types": MAPPING_LABELS,
            "error_codes": ERROR_LABELS,
        },
    )


@router.get("/dashboard", response_model=ResponseModel, summary="工作台顶部指标")
def dashboard(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    data = ErpConnectorDashboardService(db).summary(_tenant_id(user))
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/connectors", response_model=ResponseModel, summary="连接器配置列表")
def list_connectors(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    rows = svc.list_configs(_tenant_id(user))
    return ResponseModel(
        code=200,
        message="ok",
        data={"items": [svc.serialize(r) for r in rows]},
    )


@router.post("/connectors", response_model=ResponseModel, summary="新建连接器配置")
def create_connector(
    body: ErpConnectorConfigCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    try:
        row = svc.create(_tenant_id(user), body.model_dump(), operator_id=user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="已创建", data=svc.serialize(row))


@router.put(
    "/connectors/{config_id}",
    response_model=ResponseModel,
    summary="更新连接器配置",
)
def update_connector(
    config_id: int,
    body: ErpConnectorConfigUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    try:
        row = svc.update(
            _tenant_id(user),
            config_id,
            body.model_dump(exclude_unset=True),
            operator_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="已保存", data=svc.serialize(row))


@router.delete(
    "/connectors/{config_id}",
    response_model=ResponseModel,
    summary="删除连接器配置",
)
def delete_connector(
    config_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    try:
        svc.delete(_tenant_id(user), config_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return ResponseModel(code=200, message="已删除", data={"id": config_id})


@router.post(
    "/connectors/{config_id}/test",
    response_model=ResponseModel,
    summary="测试连接器连通性",
)
def test_connector(
    config_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    try:
        result = svc.test_connection(_tenant_id(user), config_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return ResponseModel(code=200, message="ok", data=result)


@router.get("/mappings", response_model=ResponseModel, summary="主数据映射列表")
def list_mappings(
    mapping_type: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    unmapped_only: bool = Query(False),
    is_active: Optional[bool] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    data = ErpMasterMappingService(db).list_mappings(
        _tenant_id(user),
        mapping_type=mapping_type,
        keyword=keyword,
        unmapped_only=unmapped_only,
        is_active=is_active,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/mappings/unmapped-summary",
    response_model=ResponseModel,
    summary="未映射项一键汇总",
)
def unmapped_summary(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    data = ErpMasterMappingService(db).unmapped_summary(_tenant_id(user))
    return ResponseModel(code=200, message="ok", data=data)


@router.post("/mappings", response_model=ResponseModel, summary="新增/更新映射")
def upsert_mapping(
    body: ErpMasterMappingUpsert,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpMasterMappingService(db)
    try:
        row = svc.upsert(_tenant_id(user), body.model_dump(), operator_id=user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="已保存", data=svc.serialize(row))


@router.delete(
    "/mappings/{mapping_id}",
    response_model=ResponseModel,
    summary="删除映射",
)
def delete_mapping(
    mapping_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpMasterMappingService(db)
    try:
        svc.delete(_tenant_id(user), mapping_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return ResponseModel(code=200, message="已删除", data={"id": mapping_id})


@router.post("/sync/import", response_model=ResponseModel, summary="导入/拉取并清洗")
def sync_import(
    body: ErpImportRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    payload: Any = None
    if body.payload_items:
        payload = body.payload_items
    elif body.payload_text:
        payload = body.payload_text
    svc = ErpSyncService(db)
    try:
        data = svc.run_import(
            _tenant_id(user),
            connector_type=body.connector_type,
            document_type=body.document_type,
            payload=payload,
            connector_id=body.connector_id,
            accounting_period=body.accounting_period,
            use_builtin_template=body.use_builtin_template,
            source_mode=body.source_mode,
            operator_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="清洗完成", data=data)


@router.get("/batches", response_model=ResponseModel, summary="同步清洗批次台账")
def list_batches(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    data = ErpSyncService(db).list_batches(
        _tenant_id(user),
        offset=pagination.offset,
        limit=pagination.limit,
        status=status,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/batches/{batch_id}",
    response_model=ResponseModel,
    summary="批次详情",
)
def get_batch(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    svc = ErpSyncService(db)
    row = svc.get_batch(_tenant_id(user), batch_id)
    if not row:
        raise HTTPException(404, "批次不存在")
    return ResponseModel(code=200, message="ok", data=svc.serialize_batch(row))


@router.get(
    "/batches/{batch_id}/errors",
    response_model=ResponseModel,
    summary="批次脏数据明细",
)
def list_batch_errors(
    batch_id: int,
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    svc = ErpSyncService(db)
    try:
        data = svc.list_errors(
            _tenant_id(user),
            batch_id,
            offset=pagination.offset,
            limit=pagination.limit,
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/batches/{batch_id}/errors/export",
    summary="导出脏数据 CSV",
)
def export_batch_errors(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Response:
    svc = ErpSyncService(db)
    try:
        content = svc.export_errors_csv(_tenant_id(user), batch_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="erp_cleaning_errors_{batch_id}.csv"'
            )
        },
    )


@router.post(
    "/batches/{batch_id}/rerun",
    response_model=ResponseModel,
    summary="修正后重跑批次脏数据",
)
def rerun_batch(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    svc = ErpSyncService(db)
    try:
        data = svc.rerun_batch(_tenant_id(user), batch_id, operator_id=user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="重跑完成", data=data)
