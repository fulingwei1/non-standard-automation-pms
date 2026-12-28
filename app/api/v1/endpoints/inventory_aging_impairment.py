"""存货库龄分析与呆滞料跌价准备 API。按租户隔离，金额 Decimal。"""

from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.inventory_aging_impairment import (
    InvAgingAuditLog,
    InvAgingLine,
    InvAgingPolicy,
    InvAgingWorksheet,
    InvStaleItem,
)
from app.models.user import User
from app.services.inventory_aging_impairment import aging, policy, worksheet
from app.services.inventory_aging_impairment.audit import write_audit
from app.services.inventory_aging_impairment.rules import (
    BUCKET_LABELS,
    CLASS_LABELS,
    DISPOSAL_ADVICE,
    METHODS,
    STALE_REASONS,
    to_date,
)


def has_table(db: Session, model) -> bool:
    return inspect(db.connection()).has_table(model.__tablename__)


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    if not user.tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    required = (
        InvAgingPolicy,
        InvAgingWorksheet,
        InvAgingLine,
        InvStaleItem,
        InvAgingAuditLog,
    )
    if not all(has_table(db, m) for m in required):
        raise HTTPException(
            503,
            "存货库龄跌价表未安装，请执行 20261228_inventory_aging_impairment 增量迁移",
        )


router = APIRouter(
    prefix="/inventory-aging-impairment",
    tags=["存货库龄与跌价准备"],
    dependencies=[
        Depends(security.require_permission("inventory:view")),
        Depends(ready),
    ],
)
Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PolicyUpsert(StrictModel):
    inventory_class: str
    aging_bucket: str
    rate: str
    method: str = "MAX"
    remark: str = ""
    is_active: bool = True


class WorksheetCreate(StrictModel):
    period: str = Field(..., min_length=7, max_length=7)
    as_of_date: Optional[str] = None
    note: str = ""
    nrv_by_code: Dict[str, str] = Field(default_factory=dict)
    hints: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    request_id: Optional[str] = None


class WorksheetConfirm(StrictModel):
    request_id: Optional[str] = None


class StaleUpdate(StrictModel):
    status: Optional[str] = None
    disposal_advice: Optional[str] = None
    note: Optional[str] = None
    request_id: Optional[str] = None


def _call(db: Session, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("/meta")
def meta():
    return {
        "buckets": [
            {"code": k, "label": v} for k, v in BUCKET_LABELS.items()
        ],
        "inventory_classes": [
            {"code": k, "label": v} for k, v in CLASS_LABELS.items()
        ],
        "stale_reasons": [
            {"code": k, "label": v} for k, v in STALE_REASONS.items()
        ],
        "disposal_advice": [
            {"code": k, "label": v} for k, v in DISPOSAL_ADVICE.items()
        ],
        "methods": list(METHODS),
    }


@router.get("/summary")
def summary(
    as_of_date: Optional[str] = Query(None, description="库龄截止日 YYYY-MM-DD"),
    db: Session = Database,
    user: User = Actor,
):
    as_of = to_date(as_of_date) if as_of_date else None
    if as_of_date and as_of is None:
        raise HTTPException(422, "截止日期格式无效")
    if as_of is None:
        from datetime import date as date_cls

        as_of = date_cls.today()
    result = aging.aging_summary(db, user.tenant_id, as_of)
    # 摘要接口不回传全量明细，避免过大响应
    return {
        "as_of_date": result["as_of_date"],
        "buckets": result["buckets"],
        "line_count": result["line_count"],
        "stale_count": result["stale_count"],
        "total_book_cost": result["total_book_cost"],
        "total_provision": result["total_provision"],
        "total_net": result["total_net"],
    }


@router.get("/policies")
def get_policies(db: Session = Database, user: User = Actor):
    return {"items": policy.list_policies(db, user.tenant_id)}


@router.put("/policies")
def put_policy(
    body: PolicyUpsert,
    db: Session = Database,
    user: User = Depends(security.require_permission("inventory:update")),
):
    row = _call(
        db,
        policy.upsert_policy,
        user.tenant_id,
        inventory_class=body.inventory_class,
        aging_bucket=body.aging_bucket,
        rate=body.rate,
        method=body.method,
        remark=body.remark,
        is_active=body.is_active,
    )
    write_audit(
        db,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="UPSERT_POLICY",
        target_type="policy",
        target_id=row.id,
        detail=body.model_dump(),
    )
    db.commit()
    return {
        "id": row.id,
        "inventory_class": row.inventory_class,
        "aging_bucket": row.aging_bucket,
        "rate": str(row.rate),
        "method": row.method,
        "is_active": bool(row.is_active),
        "remark": row.remark or "",
    }


@router.get("/worksheets")
def worksheets(
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    rows = worksheet.list_worksheets(db, user.tenant_id, period=period)
    items = [
        worksheet.serialize_worksheet(db, ws, include_lines=False)
        for ws in rows
    ]
    page = items[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response(page, len(items))


@router.post("/worksheets")
def create_worksheet(
    body: WorksheetCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("inventory:update")),
):
    if body.request_id:
        try:
            UUID(body.request_id)
        except ValueError as exc:
            raise HTTPException(422, "request_id 须为 UUID") from exc
    as_of = worksheet.parse_as_of(body.as_of_date, body.period)
    ws = _call(
        db,
        worksheet.create_worksheet,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        period=body.period,
        as_of_date=as_of,
        nrv_by_code=body.nrv_by_code,
        hints=body.hints,
        note=body.note,
        request_id=body.request_id,
    )
    db.commit()
    db.refresh(ws)
    return worksheet.serialize_worksheet(db, ws)


@router.get("/worksheets/{worksheet_id}")
def get_worksheet(
    worksheet_id: int,
    db: Session = Database,
    user: User = Actor,
):
    ws = _call(db, worksheet.get_worksheet, user.tenant_id, worksheet_id)
    return worksheet.serialize_worksheet(db, ws)


@router.post("/worksheets/{worksheet_id}/confirm")
def confirm_worksheet(
    worksheet_id: int,
    body: WorksheetConfirm,
    db: Session = Database,
    user: User = Depends(security.require_permission("inventory:update")),
):
    ws = _call(
        db,
        worksheet.confirm_worksheet,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        worksheet_id=worksheet_id,
        request_id=body.request_id,
    )
    db.commit()
    db.refresh(ws)
    return worksheet.serialize_worksheet(db, ws, include_lines=False)


@router.get("/worksheets/{worksheet_id}/export.csv")
def export_worksheet_csv(
    worksheet_id: int,
    db: Session = Database,
    user: User = Actor,
):
    content = _call(db, worksheet.export_csv, user.tenant_id, worksheet_id)
    write_audit(
        db,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="EXPORT_CSV",
        target_type="worksheet",
        target_id=worksheet_id,
        detail={"bytes": len(content)},
    )
    db.commit()
    filename = f"inventory_aging_impairment_{worksheet_id}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/stale-items")
def stale_items(
    period: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    q = db.query(InvStaleItem).filter(InvStaleItem.tenant_id == user.tenant_id)
    if period:
        q = q.filter(InvStaleItem.period == period)
    if status:
        q = q.filter(InvStaleItem.status == status)
    q = apply_keyword_filter(
        q, InvStaleItem, keyword, ["material_code", "material_name", "location"]
    )
    total = q.count()
    q = q.order_by(InvStaleItem.aging_days.desc(), InvStaleItem.id)
    q = apply_pagination(q, pagination.offset, pagination.limit)
    rows = q.all()
    return pagination.to_response(
        [worksheet.serialize_stale(r) for r in rows], total
    )


@router.patch("/stale-items/{item_id}")
def patch_stale_item(
    item_id: int,
    body: StaleUpdate,
    db: Session = Database,
    user: User = Depends(security.require_permission("inventory:update")),
):
    item = _call(
        db,
        worksheet.update_stale_disposal,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        item_id=item_id,
        status=body.status,
        disposal_advice=body.disposal_advice,
        note=body.note,
        request_id=body.request_id,
    )
    db.commit()
    db.refresh(item)
    return worksheet.serialize_stale(item)


@router.get("/audit-logs")
def audit_logs(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    q = db.query(InvAgingAuditLog).filter(
        InvAgingAuditLog.tenant_id == user.tenant_id
    )
    total = q.count()
    q = q.order_by(InvAgingAuditLog.id.desc())
    q = apply_pagination(q, pagination.offset, pagination.limit)
    rows = q.all()
    items = [
        {
            "id": r.id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "actor_id": r.actor_id,
            "request_id": r.request_id,
            "digest": r.digest,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return pagination.to_response(items, total)


# 呆滞料优先领用子路由（同一模块前缀下）
from app.api.v1.endpoints.inventory_aging_slow_moving import (  # noqa: E402
    router as slow_moving_router,
)

router.include_router(slow_moving_router)
