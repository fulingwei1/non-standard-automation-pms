# -*- coding: utf-8 -*-
"""ERP 数据接口及清洗流水线 API。"""

from contextlib import contextmanager
from typing import Any, Iterator, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.erp_connector import (
    ErpConnectorConfigCreate,
    ErpConnectorConfigUpdate,
    ErpImportRequest,
    ErpMasterMappingUpdate,
    ErpMasterMappingUpsert,
    ErpRerunRequest,
    RdmWebhookRequest,
)
from app.services.erp_connector import (
    ErpConnectorConfigService,
    ErpConnectorDashboardService,
    ErpLedgerService,
    ErpMasterMappingService,
    ErpSyncService,
)
from app.services.erp_connector import constants as c
from app.services.erp_connector import master_data
from app.services.erp_connector.errors import NotFoundError
from app.services.erp_connector.evidence_bridge import publish_evidence
from app.services.erp_connector.payload import decode_upload
from app.services.erp_connector.rd_compliance import RdComplianceService
from app.services.erp_connector.rd_service import RdIntegrationService
from app.services.erp_connector.templates import template_csv, template_rows

router = APIRouter(prefix="/finance/erp-connector", tags=["finance-erp-connector"])


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(400, "当前用户缺少 tenant_id")
    return int(user.tenant_id)


def _ok(data: Any, message: str = "ok") -> ResponseModel:
    return ResponseModel(code=200, message=message, data=data)


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _payload(body: ErpRerunRequest) -> Any:
    if body.file_base64:
        return decode_upload(body.file_base64)
    return body.payload_items or body.payload_text


@router.get("/meta", response_model=ResponseModel, summary="连接器元数据枚举")
def get_meta(user: User = Depends(security.require_permission("finance:erp_connector:read"))) -> Any:
    return _ok({
        "connector_types": c.CONNECTOR_LABELS,
        "document_types": c.DOCUMENT_LABELS,
        "mapping_types": c.MAPPING_LABELS,
        "error_codes": c.ERROR_LABELS,
        "rd_document_types": {k: c.DOCUMENT_LABELS[k] for k in c.RD_DOCUMENT_TYPES},
        "rd_alert_codes": c.RD_ALERT_LABELS,
    })


@router.get("/templates", response_model=ResponseModel, summary="内置标准模板")
def get_template(
    connector_type: str = Query(...),
    document_type: str = Query(...),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    with _errors():
        return _ok({
            "rows": template_rows(connector_type, document_type),
            "csv": template_csv(connector_type, document_type),
        })


@router.get("/dashboard", response_model=ResponseModel, summary="工作台顶部指标")
def dashboard(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    return _ok(ErpConnectorDashboardService(db).summary(_tenant_id(user)))


@router.get("/connectors", response_model=ResponseModel, summary="连接器配置列表")
def list_connectors(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    return _ok({"items": [svc.serialize(r) for r in svc.list_configs(_tenant_id(user))]})


@router.post("/connectors", response_model=ResponseModel, summary="新建连接器配置")
def create_connector(
    body: ErpConnectorConfigCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    with _errors():
        row = svc.create(_tenant_id(user), body.model_dump(), operator_id=user.id)
    return _ok(svc.serialize(row), "已创建")


@router.put("/connectors/{config_id}", response_model=ResponseModel, summary="更新连接器配置")
def update_connector(
    config_id: int,
    body: ErpConnectorConfigUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpConnectorConfigService(db)
    with _errors():
        row = svc.update(
            _tenant_id(user), config_id, body.model_dump(exclude_unset=True), operator_id=user.id
        )
    return _ok(svc.serialize(row), "已保存")


@router.delete("/connectors/{config_id}", response_model=ResponseModel, summary="删除连接器配置")
def delete_connector(
    config_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    with _errors():
        ErpConnectorConfigService(db).delete(_tenant_id(user), config_id)
    return _ok({"id": config_id}, "已删除")


@router.post("/connectors/{config_id}/test", response_model=ResponseModel, summary="测试连接器连通性")
def test_connector(
    config_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    with _errors():
        return _ok(ErpConnectorConfigService(db).test_connection(_tenant_id(user), config_id))


@router.get("/mappings", response_model=ResponseModel, summary="主数据映射列表")
def list_mappings(
    mapping_type: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    unmapped_only: bool = Query(False),
    is_active: Optional[bool] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    tenant_id = _tenant_id(user)
    svc = ErpMasterMappingService(db)
    if unmapped_only:
        found = svc.unmapped_items(tenant_id, mapping_type=mapping_type, keyword=keyword)
        items = found[pagination.offset: pagination.offset + pagination.limit]
        master_data.suggest(db, tenant_id, items)
        return _ok(pagination.to_response(items, len(found)))
    items, total = svc.list_mappings(
        tenant_id, mapping_type=mapping_type, keyword=keyword, is_active=is_active,
        offset=pagination.offset, limit=pagination.limit,
    )
    return _ok(pagination.to_response(items, total))


@router.get("/mappings/unmapped-summary", response_model=ResponseModel, summary="未映射项一键汇总")
def unmapped_summary(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    return _ok(ErpMasterMappingService(db).unmapped_summary(_tenant_id(user)))


@router.post("/mappings/import-existing", response_model=ResponseModel, summary="导入系统已有映射")
def import_existing_mappings(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    with _errors():
        data = ErpMasterMappingService(db).import_existing(_tenant_id(user), operator_id=user.id)
    return _ok(data, "导入完成")


@router.post("/mappings", response_model=ResponseModel, summary="新增/更新映射")
def upsert_mapping(
    body: ErpMasterMappingUpsert,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpMasterMappingService(db)
    with _errors():
        row = svc.upsert(
            _tenant_id(user), body.model_dump(exclude_unset=True), operator_id=user.id
        )
    return _ok(svc.serialize(row), "已保存")


@router.put("/mappings/{mapping_id}", response_model=ResponseModel, summary="修改映射")
def update_mapping(
    mapping_id: int,
    body: ErpMasterMappingUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    svc = ErpMasterMappingService(db)
    with _errors():
        row = svc.update(
            _tenant_id(user), mapping_id, body.model_dump(exclude_unset=True), operator_id=user.id
        )
    return _ok(svc.serialize(row), "已保存")


@router.delete("/mappings/{mapping_id}", response_model=ResponseModel, summary="删除映射")
def delete_mapping(
    mapping_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:write")),
) -> Any:
    with _errors():
        ErpMasterMappingService(db).delete(_tenant_id(user), mapping_id)
    return _ok({"id": mapping_id}, "已删除")


@router.post("/sync/import", response_model=ResponseModel, summary="导入/拉取并清洗")
def sync_import(
    body: ErpImportRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    with _errors():
        data = ErpSyncService(db).run_import(
            _tenant_id(user),
            connector_type=body.connector_type,
            document_type=body.document_type,
            payload=_payload(body),
            connector_id=body.connector_id,
            accounting_period=body.accounting_period,
            default_entity_code=body.default_entity_code,
            use_builtin_template=body.use_builtin_template,
            source_mode=body.source_mode,
            operator_id=user.id,
        )
    return _ok(data, "清洗完成")


@router.post("/rdm/webhook", response_model=ResponseModel, summary="接收飞书 RDM 推送")
def rdm_webhook(
    body: RdmWebhookRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    bundles = {entity: getattr(body, entity) or [] for entity in c.RD_ENTITIES}
    with _errors():
        if body.records:
            if not body.entity:
                raise ValueError("推送 records 时必须指定 entity")
            bundles[body.entity] = [*(bundles.get(body.entity) or []), *body.records]
        batches = RdIntegrationService(db).receive(
            _tenant_id(user), bundles, connector_id=body.connector_id,
            accounting_period=body.accounting_period, operator_id=user.id,
        )
    return _ok({"event_id": body.event_id, "batches": batches}, "清洗完成")


@router.post("/rdm/simulate", response_model=ResponseModel, summary="飞书 RDM 示例数据模拟同步")
def rdm_simulate(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    with _errors():
        batches = RdIntegrationService(db).simulate(_tenant_id(user), operator_id=user.id)
    return _ok({"batches": batches}, "模拟同步完成")


@router.get("/rdm/overview", response_model=ResponseModel, summary="飞书 RDM 接入概览")
def rdm_overview(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    return _ok(RdIntegrationService(db).overview(_tenant_id(user)))


@router.get("/rdm/alerts", response_model=ResponseModel, summary="飞书 RDM 研发合规红灯")
def list_rdm_alerts(
    batch_id: Optional[int] = Query(None),
    alert_code: Optional[str] = Query(None),
    sample: Optional[bool] = Query(None, description="true 仅样例，false 仅真实数据"),
    include_resolved: bool = Query(False),
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    items, total = RdComplianceService(db).list_alerts(
        _tenant_id(user), offset=pagination.offset, limit=pagination.limit, batch_id=batch_id,
        alert_code=alert_code, sample=sample, include_resolved=include_resolved, keyword=keyword,
    )
    return _ok(pagination.to_response(items, total))


@router.get("/batches", response_model=ResponseModel, summary="同步清洗批次台账")
def list_batches(
    status: Optional[str] = Query(None),
    document_type: Optional[str] = Query(None),
    connector_type: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    items, total = ErpLedgerService(db).list_batches(
        _tenant_id(user), offset=pagination.offset, limit=pagination.limit,
        status=status, document_type=document_type, connector_type=connector_type, keyword=keyword,
    )
    return _ok(pagination.to_response(items, total))


@router.get("/batches/{batch_id}", response_model=ResponseModel, summary="批次详情")
def get_batch(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    with _errors():
        return _ok(ErpLedgerService(db).batch_detail(_tenant_id(user), batch_id))


@router.get("/batches/{batch_id}/records", response_model=ResponseModel, summary="批次清洗结果")
def list_batch_records(
    batch_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    with _errors():
        items, total = ErpLedgerService(db).list_records(
            _tenant_id(user), batch_id, offset=pagination.offset, limit=pagination.limit
        )
    return _ok(pagination.to_response(items, total))


@router.get("/batches/{batch_id}/errors", response_model=ResponseModel, summary="批次脏数据明细")
def list_batch_errors(
    batch_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Any:
    with _errors():
        items, total = ErpLedgerService(db).list_errors(
            _tenant_id(user), batch_id, offset=pagination.offset, limit=pagination.limit
        )
    return _ok(pagination.to_response(items, total))


@router.get("/batches/{batch_id}/errors/export", summary="导出脏数据 CSV")
def export_batch_errors(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:read")),
) -> Response:
    with _errors():
        content = ErpLedgerService(db).export_errors_csv(_tenant_id(user), batch_id)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="erp_cleaning_errors_{batch_id}.csv"'},
    )


@router.post("/batches/{batch_id}/rerun", response_model=ResponseModel, summary="修正后重跑批次脏数据")
def rerun_batch(
    batch_id: int,
    body: Optional[ErpRerunRequest] = Body(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    body = body or ErpRerunRequest()
    with _errors():
        data = ErpSyncService(db).rerun_batch(
            _tenant_id(user), batch_id, payload=_payload(body),
            accounting_period=body.accounting_period, operator_id=user.id,
        )
    return _ok(data, "重跑完成")


@router.post(
    "/batches/{batch_id}/publish-evidence",
    response_model=ResponseModel,
    summary="登记为凭证外部证据",
    dependencies=[Depends(security.require_permission("finance:voucher_evidence:write"))],
)
def publish_batch_evidence(
    batch_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance:erp_connector:sync")),
) -> Any:
    _tenant_id(user)
    with _errors():
        return _ok(publish_evidence(db, user, batch_id), "登记完成")
