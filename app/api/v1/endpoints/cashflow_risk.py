# -*- coding: utf-8 -*-
"""收款节点资金占用测算与回款风控 API。"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.business_support.delivery import DeliveryOrder
from app.models.cashflow_risk import (
    CfrCapitalOccupationSnapshot,
    CfrCollectionFollowup,
    CfrSpecialShipApproval,
    CfrTenantConfig,
)
from app.models.user import User
from app.schemas.cashflow_risk import (
    CollectionFollowupCreate,
    ConfigUpdateRequest,
    OccupationCalculateRequest,
    OccupationCompareRequest,
    SpecialShipReviewRequest,
    SpecialShipSubmitRequest,
)
from app.schemas.common import ResponseModel
from app.services.cashflow_risk import (
    aging_collection,
    config_service,
    forecast,
    ship_payment_check,
    snapshot_service,
    special_ship_service,
    warranty_reminder,
)

MODULE_MODELS = (
    CfrTenantConfig,
    CfrCapitalOccupationSnapshot,
    CfrSpecialShipApproval,
    CfrCollectionFollowup,
)


def _tables_ready(db: Session) -> bool:
    try:
        insp = sa_inspect(db.bind)
        return all(insp.has_table(m.__tablename__) for m in MODULE_MODELS)
    except Exception:
        return False


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    if user.tenant_id is None and not user.is_superuser:
        raise HTTPException(403, "缺少租户上下文")
    if not _tables_ready(db):
        raise HTTPException(
            503,
            "回款风控表未安装，请执行 20261229_cashflow_risk_loop 增量迁移",
        )


router = APIRouter(
    prefix="/cashflow-risk",
    tags=["回款风控与资金占用"],
    dependencies=[Depends(ready)],
)


def _tid(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "缺少租户上下文")
    return int(user.tenant_id)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


# ---------- 配置 ----------


@router.get("/config", response_model=ResponseModel[Any])
def get_config(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    row = config_service.get_or_create_config(db, _tid(user))
    db.commit()
    return ResponseModel(code=200, message="ok", data=config_service.serialize_config(row))


@router.put("/config", response_model=ResponseModel[Any])
def put_config(
    body: ConfigUpdateRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:config")),
):
    row = _call(
        config_service.update_config,
        db,
        _tid(user),
        user.id,
        annual_capital_cost_rate=body.annual_capital_cost_rate,
        net_margin_redline=body.net_margin_redline,
        enable_special_ship=body.enable_special_ship,
        warranty_remind_days=body.warranty_remind_days,
    )
    db.commit()
    return ResponseModel(code=200, message="配置已更新", data=config_service.serialize_config(row))


# ---------- 资金占用测算 ----------


@router.post("/occupation/calculate", response_model=ResponseModel[Any])
def calculate_occupation(
    body: OccupationCalculateRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:calculate")),
):
    tid = _tid(user)
    payload = body.model_dump()
    result = _call(snapshot_service.calculate_with_tenant_defaults, db, tid, payload)
    snap = None
    if body.save_snapshot:
        snap = _call(
            snapshot_service.save_snapshot,
            db,
            tid,
            user.id,
            payload=payload,
            scheme_name=body.scheme_name,
            project_id=body.project_id,
            quote_id=body.quote_id,
            contract_id=body.contract_id,
            result=result,
        )
        db.commit()
        return ResponseModel(
            code=200,
            message="测算完成并已保存快照",
            data={
                "result": result,
                "snapshot": snapshot_service.serialize_snapshot(snap),
            },
        )
    db.commit()
    return ResponseModel(code=200, message="测算完成", data={"result": result})


@router.post("/occupation/snapshots", response_model=ResponseModel[Any])
def create_snapshot(
    body: OccupationCalculateRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:calculate")),
):
    tid = _tid(user)
    payload = body.model_dump()
    result = _call(snapshot_service.calculate_with_tenant_defaults, db, tid, payload)
    snap = _call(
        snapshot_service.save_snapshot,
        db,
        tid,
        user.id,
        payload=payload,
        scheme_name=body.scheme_name or result.get("payment_scheme", ""),
        project_id=body.project_id,
        quote_id=body.quote_id,
        contract_id=body.contract_id,
        result=result,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="快照已保存",
        data=snapshot_service.serialize_snapshot(snap),
    )


@router.get("/occupation/snapshots", response_model=ResponseModel[Any])
def list_snapshots(
    project_id: Optional[int] = Query(None),
    quote_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    rows = snapshot_service.list_snapshots(
        db, _tid(user), project_id=project_id, quote_id=quote_id, limit=limit
    )
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [snapshot_service.serialize_snapshot(r) for r in rows],
            "total": len(rows),
        },
    )


@router.get("/occupation/snapshots/{snapshot_id}", response_model=ResponseModel[Any])
def get_snapshot(
    snapshot_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    row = snapshot_service.get_snapshot(db, _tid(user), snapshot_id)
    if not row:
        raise HTTPException(404, "快照不存在")
    return ResponseModel(
        code=200, message="ok", data=snapshot_service.serialize_snapshot(row)
    )


@router.post("/occupation/compare", response_model=ResponseModel[Any])
def compare_schemes(
    body: OccupationCompareRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:calculate")),
):
    base = body.model_dump(exclude={"schemes"})
    data = _call(
        snapshot_service.compare_schemes,
        db,
        _tid(user),
        base_payload=base,
        schemes=body.schemes,
    )
    return ResponseModel(code=200, message="ok", data=data)


# ---------- 发货收款校验 / 特批 ----------


@router.get("/ship-check/{delivery_id}", response_model=ResponseModel[Any])
def ship_check(
    delivery_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    delivery = db.query(DeliveryOrder).filter(DeliveryOrder.id == delivery_id).first()
    if not delivery:
        raise HTTPException(404, "发货单不存在")
    data = ship_payment_check.check_delivery_payment(
        db, delivery, tenant_id=_tid(user)
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.post("/special-ship/request", response_model=ResponseModel[Any])
def special_ship_request(
    body: SpecialShipSubmitRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:special_ship_request")),
):
    row = _call(
        special_ship_service.submit_special_ship,
        db,
        _tid(user),
        user.id,
        delivery_order_id=body.delivery_order_id,
        justification=body.justification,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="特批申请已提交",
        data=special_ship_service.serialize_special_ship(row),
    )


@router.post("/special-ship/{approval_id}/review", response_model=ResponseModel[Any])
def special_ship_review(
    approval_id: int,
    body: SpecialShipReviewRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:special_ship_approve")),
):
    row = _call(
        special_ship_service.review_special_ship,
        db,
        _tid(user),
        user.id,
        approval_id=approval_id,
        approve=body.approve,
        review_note=body.review_note,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="已审批",
        data=special_ship_service.serialize_special_ship(row),
    )


@router.get("/special-ship", response_model=ResponseModel[Any])
def list_special_ships(
    status: Optional[str] = Query(None),
    delivery_order_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    rows = special_ship_service.list_special_ships(
        db, _tid(user), status=status, delivery_order_id=delivery_order_id
    )
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [special_ship_service.serialize_special_ship(r) for r in rows],
            "total": len(rows),
        },
    )


# ---------- 账龄 / 催收 ----------


@router.get("/aging/overdue", response_model=ResponseModel[Any])
def aging_overdue(
    as_of: Optional[date] = Query(None),
    project_id: Optional[int] = Query(None),
    customer_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    data = aging_collection.list_overdue_milestones(
        db,
        _tid(user),
        as_of=as_of,
        project_id=project_id,
        customer_id=customer_id,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.post("/collections", response_model=ResponseModel[Any])
def create_collection(
    body: CollectionFollowupCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:collect")),
):
    row = _call(
        aging_collection.create_followup,
        db,
        _tid(user),
        user.id,
        payment_plan_id=body.payment_plan_id,
        contact_name=body.contact_name,
        collection_method=body.collection_method,
        result_note=body.result_note,
        promised_payment_date=body.promised_payment_date,
        next_follow_up_date=body.next_follow_up_date,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="催收记录已登记",
        data=aging_collection.serialize_followup(row),
    )


@router.get("/collections", response_model=ResponseModel[Any])
def list_collections(
    payment_plan_id: Optional[int] = Query(None),
    customer_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    rows = aging_collection.list_followups(
        db,
        _tid(user),
        payment_plan_id=payment_plan_id,
        customer_id=customer_id,
        limit=limit,
    )
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [aging_collection.serialize_followup(r) for r in rows],
            "total": len(rows),
        },
    )


# ---------- 质保金 / 预测 / 看板 ----------


@router.get("/warranty/upcoming", response_model=ResponseModel[Any])
def warranty_upcoming(
    as_of: Optional[date] = Query(None),
    remind_days: Optional[int] = Query(None, ge=1, le=365),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    data = warranty_reminder.list_upcoming_warranty(
        db, _tid(user), as_of=as_of, remind_days=remind_days
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/forecast", response_model=ResponseModel[Any])
def get_forecast(
    as_of: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    data = forecast.cashflow_forecast(db, _tid(user), as_of=as_of)
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/dashboard", response_model=ResponseModel[Any])
def get_dashboard(
    as_of: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("cashflow_risk:read")),
):
    data = forecast.dashboard_payload(db, _tid(user), as_of=as_of)
    return ResponseModel(code=200, message="ok", data=data)
