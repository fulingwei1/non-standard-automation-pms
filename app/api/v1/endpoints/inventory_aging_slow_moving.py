"""呆滞料优先领用：匹配 / 预留 / 跳过留痕 API。"""

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.inventory_aging_impairment import (
    InvStaleReuseReservation,
    InvStaleSkipJustification,
)
from app.models.user import User
from app.services.inventory_aging_impairment import reuse
from app.services.inventory_aging_impairment.rules import to_date

router = APIRouter(prefix="/slow-moving", tags=["呆滞料优先领用"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MatchItem(StrictModel):
    material_id: Optional[int] = None
    material_code: Optional[str] = None
    keyword: Optional[str] = None
    specification: Optional[str] = None
    category_id: Optional[int] = None
    quantity: Optional[str] = None


class MatchRequest(StrictModel):
    items: List[MatchItem] = Field(default_factory=list, min_length=1)
    as_of_date: Optional[str] = None


class ReserveRequest(StrictModel):
    stock_id: int
    quantity: str
    source_type: str
    source_id: Optional[int] = None
    source_ref: str = ""
    project_id: Optional[int] = None
    note: str = ""
    request_id: Optional[str] = None
    as_of_date: Optional[str] = None


class SkipRequest(StrictModel):
    material_code: str
    reason_code: str
    reason_note: str = Field(..., min_length=2)
    source_type: str
    material_id: Optional[int] = None
    material_name: str = ""
    candidate_stock_id: Optional[int] = None
    candidate_qty: str = "0"
    candidate_saved_amount: str = "0"
    source_id: Optional[int] = None
    source_ref: str = ""
    project_id: Optional[int] = None
    request_id: Optional[str] = None


def _tables_ready(db: Session) -> bool:
    return all(
        inspect(db.connection()).has_table(m.__tablename__)
        for m in (InvStaleReuseReservation, InvStaleSkipJustification)
    )


def _call(db: Session, fn, **kwargs):
    try:
        return fn(db, **kwargs)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.post("/match-candidates")
def match_candidates(
    body: MatchRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("inventory:view")),
):
    as_of = to_date(body.as_of_date) if body.as_of_date else None
    if body.as_of_date and as_of is None:
        raise HTTPException(422, "截止日期格式无效")
    items = [item.model_dump(exclude_none=True) for item in body.items]
    return reuse.match_candidates(db, user.tenant_id, items, as_of=as_of)


@router.post("/reserve-reuse")
def reserve_reuse(
    body: ReserveRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("inventory:update")),
):
    if not _tables_ready(db):
        raise HTTPException(
            503,
            "呆滞料复用表未安装，请执行 20261228_inventory_aging_impairment_reuse 增量迁移",
        )
    if body.request_id:
        try:
            UUID(body.request_id)
        except ValueError as exc:
            raise HTTPException(422, "request_id 须为 UUID") from exc
    as_of = to_date(body.as_of_date) if body.as_of_date else None
    row = _call(
        db,
        reuse.reserve_reuse,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        stock_id=body.stock_id,
        quantity=body.quantity,
        source_type=body.source_type,
        source_id=body.source_id,
        source_ref=body.source_ref,
        project_id=body.project_id,
        note=body.note,
        request_id=body.request_id,
        as_of=as_of,
    )
    db.commit()
    db.refresh(row)
    return reuse.serialize_reuse(row)


@router.post("/skip-justification")
def skip_justification(
    body: SkipRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("inventory:update")),
):
    if not _tables_ready(db):
        raise HTTPException(
            503,
            "呆滞料复用表未安装，请执行 20261228_inventory_aging_impairment_reuse 增量迁移",
        )
    if body.request_id:
        try:
            UUID(body.request_id)
        except ValueError as exc:
            raise HTTPException(422, "request_id 须为 UUID") from exc
    row = _call(
        db,
        reuse.skip_justification,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        material_code=body.material_code,
        reason_code=body.reason_code,
        reason_note=body.reason_note,
        source_type=body.source_type,
        material_id=body.material_id,
        material_name=body.material_name,
        candidate_stock_id=body.candidate_stock_id,
        candidate_qty=body.candidate_qty,
        candidate_saved_amount=body.candidate_saved_amount,
        source_id=body.source_id,
        source_ref=body.source_ref,
        project_id=body.project_id,
        request_id=body.request_id,
    )
    db.commit()
    db.refresh(row)
    return reuse.serialize_skip(row)


@router.get("/reuse-dashboard")
def reuse_dashboard(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("inventory:view")),
):
    if not _tables_ready(db):
        return {
            "reuse_count": 0,
            "skip_count": 0,
            "reuse_rate": "0",
            "reuse_rate_pct": "0.00",
            "total_saved_amount": "0.00",
            "skip_reason_distribution": [],
            "tables_ready": False,
        }
    data = reuse.reuse_dashboard(db, user.tenant_id)
    data["tables_ready"] = True
    data["skip_reasons"] = [
        {"code": k, "label": v} for k, v in reuse.SKIP_REASONS.items()
    ]
    return data
