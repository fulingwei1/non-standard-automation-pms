# -*- coding: utf-8 -*-
"""
长交期物料齐套红绿灯 API

端点前缀: /long-lead-kit
独立模块，最小化对共享路由的改动。
"""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.long_lead_kit import (
    AlternativePlanCreate,
    AlternativePlanResponse,
    ExpediteLogCreate,
    ExpediteLogResponse,
    LongLeadKitConfigResponse,
    LongLeadKitConfigUpdate,
    LongLeadMaterialMarkRequest,
    LongLeadMaterialMarkResponse,
    PromiseHistoryResponse,
)
from app.services.long_lead_kit import LongLeadKitService

router = APIRouter(prefix="/long-lead-kit", tags=["长交期齐套红绿灯"])


def _tenant_id(user: User) -> Optional[int]:
    return getattr(user, "tenant_id", None)


def _service(db: Session, user: User) -> LongLeadKitService:
    return LongLeadKitService(db, tenant_id=_tenant_id(user))


@router.get("/config", response_model=ResponseModel, summary="获取长交期齐套配置")
def get_config(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    config = svc.get_or_create_config(_tenant_id(current_user))
    return ResponseModel(
        code=200,
        message="ok",
        data=LongLeadKitConfigResponse.model_validate(config).model_dump(),
    )


@router.put("/config", response_model=ResponseModel, summary="更新长交期齐套配置")
def update_config(
    body: LongLeadKitConfigUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:config")),
) -> Any:
    svc = _service(db, current_user)
    config = svc.update_config(
        lead_time_threshold_days=body.lead_time_threshold_days,
        buffer_days=body.buffer_days,
        t14_warning_days=body.t14_warning_days,
        t7_critical_days=body.t7_critical_days,
        assembly_stage_code=body.assembly_stage_code,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="配置已更新",
        data=LongLeadKitConfigResponse.model_validate(config).model_dump(),
    )


@router.post("/materials/mark", response_model=ResponseModel, summary="标记长交期物料")
def mark_material(
    body: LongLeadMaterialMarkRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    mark = svc.upsert_material_mark(
        body.material_id,
        is_long_lead=body.is_long_lead,
        is_critical=body.is_critical,
        lead_time_days_override=body.lead_time_days_override,
        remark=body.remark,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="标记成功",
        data=LongLeadMaterialMarkResponse.model_validate(mark).model_dump(),
    )


@router.get("/board", response_model=ResponseModel, summary="长交期齐套红绿灯看板")
def get_board(
    traffic_light: Optional[str] = Query(None, description="RED/YELLOW/GREEN"),
    project_id: Optional[int] = Query(None),
    buyer_id: Optional[int] = Query(None),
    min_delay_days: Optional[int] = Query(None, ge=0),
    persist: bool = Query(False, description="是否持久化快照"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    data = svc.evaluate_board(
        tenant_id=_tenant_id(current_user),
        traffic_light=traffic_light,
        project_id=project_id,
        buyer_id=buyer_id,
        min_delay_days=min_delay_days,
        persist=persist,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/projects/{project_id}",
    response_model=ResponseModel,
    summary="项目长交期齐套红绿灯详情",
)
def get_project_traffic_light(
    project_id: int,
    persist: bool = Query(True, description="是否持久化快照"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    data = svc.evaluate_project(
        project_id,
        tenant_id=_tenant_id(current_user),
        persist=persist,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/bottlenecks",
    response_model=ResponseModel,
    summary="卡脖子缺料 TOP 清单",
)
def list_bottlenecks(
    traffic_light: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    buyer_id: Optional[int] = Query(None),
    min_delay_days: Optional[int] = Query(None, ge=0),
    refresh: bool = Query(False, description="先刷新看板再查询持久化清单"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    tid = _tenant_id(current_user)
    if refresh:
        svc.evaluate_board(
            tenant_id=tid,
            traffic_light=traffic_light,
            project_id=project_id,
            buyer_id=buyer_id,
            min_delay_days=min_delay_days,
            persist=True,
        )
    items = svc.list_bottleneck_items(
        tenant_id=tid,
        traffic_light=traffic_light,
        project_id=project_id,
        buyer_id=buyer_id,
        min_delay_days=min_delay_days,
    )
    data = [
        {
            "id": i.id,
            "project_id": i.project_id,
            "material_id": i.material_id,
            "material_code": i.material_code,
            "material_name": i.material_name,
            "traffic_light": i.traffic_light,
            "required_qty": float(i.required_qty or 0),
            "available_qty": float(i.available_qty or 0),
            "in_transit_qty": float(i.in_transit_qty or 0),
            "shortage_qty": float(i.shortage_qty or 0),
            "supplier_id": i.supplier_id,
            "supplier_name": i.supplier_name,
            "eta": i.eta.isoformat() if i.eta else None,
            "promised_date": i.promised_date.isoformat() if i.promised_date else None,
            "required_date": i.required_date.isoformat() if i.required_date else None,
            "delay_days": i.delay_days or 0,
            "buffer_days": i.buffer_days,
            "assembly_stage_code": i.assembly_stage_code,
            "purchase_order_id": i.purchase_order_id,
            "purchase_order_no": i.purchase_order_no,
            "buyer_id": i.buyer_id,
            "buyer_name": i.buyer_name,
            "has_purchase_order": i.has_purchase_order,
            "is_kitted": i.is_kitted,
            "alternative_plan": i.alternative_plan,
            "status": i.status,
        }
        for i in items
    ]
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/bottlenecks/{item_id}/expedite-logs",
    response_model=ResponseModel,
    summary="记录催料跟进 / 更新承诺到货日",
)
def create_expedite_log(
    item_id: int,
    body: ExpediteLogCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    log = svc.add_expedite_log(
        item_id,
        content=body.content,
        action_type=body.action_type,
        promised_date=body.promised_date,
        contact_person=body.contact_person,
        channel=body.channel,
        user=current_user,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="跟进已记录",
        data=ExpediteLogResponse.model_validate(log).model_dump(),
    )


@router.get(
    "/bottlenecks/{item_id}/expedite-logs",
    response_model=ResponseModel,
    summary="催料跟进日志列表",
)
def list_expedite_logs(
    item_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    logs = svc.list_expedite_logs(item_id, tenant_id=_tenant_id(current_user))
    return ResponseModel(
        code=200,
        message="ok",
        data=[ExpediteLogResponse.model_validate(x).model_dump() for x in logs],
    )


@router.get(
    "/promise-histories",
    response_model=ResponseModel,
    summary="承诺到货日变更历史（跳票识别）",
)
def list_promise_histories(
    item_id: Optional[int] = Query(None),
    supplier_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> Any:
    svc = _service(db, current_user)
    rows = svc.list_promise_histories(
        item_id=item_id,
        supplier_id=supplier_id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="ok",
        data=[PromiseHistoryResponse.model_validate(x).model_dump() for x in rows],
    )


@router.post(
    "/bottlenecks/{item_id}/alternatives",
    response_model=ResponseModel,
    summary="标记替代料方案",
)
def create_alternative(
    item_id: int,
    body: AlternativePlanCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:write")),
) -> Any:
    svc = _service(db, current_user)
    plan = svc.add_alternative_plan(
        item_id,
        alternative_material_id=body.alternative_material_id,
        alternative_material_code=body.alternative_material_code,
        alternative_material_name=body.alternative_material_name,
        alternative_supplier=body.alternative_supplier,
        expected_arrival_date=body.expected_arrival_date,
        description=body.description,
        user_id=current_user.id,
        tenant_id=_tenant_id(current_user),
    )
    return ResponseModel(
        code=200,
        message="替代方案已记录",
        data=AlternativePlanResponse.model_validate(plan).model_dump(),
    )


@router.get(
    "/export",
    summary="一键导出缺料催办表 CSV",
)
def export_expedite_csv(
    traffic_light: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    buyer_id: Optional[int] = Query(None),
    min_delay_days: Optional[int] = Query(None, ge=0),
    refresh: bool = Query(True),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("long_lead_kit:read")),
) -> StreamingResponse:
    svc = _service(db, current_user)
    tid = _tenant_id(current_user)
    if refresh:
        svc.evaluate_board(
            tenant_id=tid,
            traffic_light=traffic_light,
            project_id=project_id,
            buyer_id=buyer_id,
            min_delay_days=min_delay_days,
            persist=True,
        )
    headers, rows = svc.export_expedite_rows(
        tenant_id=tid,
        traffic_light=traffic_light,
        project_id=project_id,
        buyer_id=buyer_id,
        min_delay_days=min_delay_days,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    content = buffer.getvalue()
    # BOM for Excel UTF-8
    payload = ("\ufeff" + content).encode("utf-8")
    filename = f"long-lead-expedite-{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([payload]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )
