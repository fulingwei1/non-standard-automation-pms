# -*- coding: utf-8 -*-
"""发出商品台账路由。"""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.endpoints.shipped_goods_audit.common import (
    Database,
    ReadUser,
    WriteUser,
    call,
    tenant_id,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.shipped_goods_audit import ShippedGoodsLedger
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.shipped_goods_audit import (
    DashboardSummaryResponse,
    ShippedGoodsLedgerAdvance,
    ShippedGoodsLedgerCreate,
    ShippedGoodsLedgerResponse,
    ShippedGoodsLedgerUpdate,
    ShippedGoodsLedgerWriteOff,
)
from app.services.shipped_goods_audit import dashboard, ledger

router = APIRouter()


@router.get("/summary", response_model=ResponseModel[DashboardSummaryResponse])
def get_summary(
    db: Session = Database,
    current_user: User = ReadUser,
):
    tid = None if current_user.is_superuser else current_user.tenant_id
    data = dashboard.get_summary(db, tid)
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/ledgers", response_model=ResponseModel)
def list_ledgers(
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    overdue_level: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = db.query(ShippedGoodsLedger).filter(ShippedGoodsLedger.is_active.is_(True))
    query = apply_keyword_filter(
        query,
        ShippedGoodsLedger,
        keyword,
        ["ledger_no", "equipment_name", "customer_name", "project_code", "machine_code"],
    )
    if status:
        query = query.filter(ShippedGoodsLedger.status == status)
    if overdue_level:
        query = query.filter(ShippedGoodsLedger.overdue_level == overdue_level)
    total = query.count()
    rows = apply_pagination(
        query.order_by(ShippedGoodsLedger.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [ShippedGoodsLedgerResponse.model_validate(r) for r in rows],
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        },
    )


@router.post("/ledgers", response_model=ResponseModel[ShippedGoodsLedgerResponse])
def create_ledger(
    payload: ShippedGoodsLedgerCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = ledger.create_ledger(db, tenant_id(current_user), current_user.id, payload)
    return ResponseModel(
        code=200,
        message="created",
        data=ShippedGoodsLedgerResponse.model_validate(row),
    )


@router.post("/ledgers/refresh-overdue", response_model=ResponseModel)
def refresh_overdue(
    as_of_date: Optional[date] = Query(None),
    db: Session = Database,
    current_user: User = WriteUser,
):
    updated = ledger.refresh_overdue(db, tenant_id(current_user), as_of_date)
    return ResponseModel(code=200, message="ok", data={"updated": updated})


@router.get("/ledgers/{ledger_id}", response_model=ResponseModel[ShippedGoodsLedgerResponse])
def get_ledger(
    ledger_id: int,
    db: Session = Database,
    current_user: User = ReadUser,
):
    row = ledger.get_ledger(db, ledger_id)
    if not row:
        raise HTTPException(404, "台账不存在")
    return ResponseModel(
        code=200, message="ok", data=ShippedGoodsLedgerResponse.model_validate(row)
    )


@router.patch("/ledgers/{ledger_id}", response_model=ResponseModel[ShippedGoodsLedgerResponse])
def update_ledger(
    ledger_id: int,
    payload: ShippedGoodsLedgerUpdate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = ledger.get_ledger(db, ledger_id)
    if not row:
        raise HTTPException(404, "台账不存在")
    row = ledger.update_ledger(db, row, payload)
    return ResponseModel(
        code=200, message="updated", data=ShippedGoodsLedgerResponse.model_validate(row)
    )


@router.post(
    "/ledgers/{ledger_id}/advance",
    response_model=ResponseModel[ShippedGoodsLedgerResponse],
)
def advance_ledger(
    ledger_id: int,
    payload: ShippedGoodsLedgerAdvance,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = ledger.get_ledger(db, ledger_id)
    if not row:
        raise HTTPException(404, "台账不存在")
    row = call(ledger.advance_ledger, db, row, payload)
    return ResponseModel(
        code=200, message="advanced", data=ShippedGoodsLedgerResponse.model_validate(row)
    )


@router.post(
    "/ledgers/{ledger_id}/write-off",
    response_model=ResponseModel[ShippedGoodsLedgerResponse],
)
def write_off_ledger(
    ledger_id: int,
    payload: ShippedGoodsLedgerWriteOff,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = ledger.get_ledger(db, ledger_id)
    if not row:
        raise HTTPException(404, "台账不存在")
    row = call(ledger.write_off_ledger, db, row, payload)
    return ResponseModel(
        code=200, message="written_off", data=ShippedGoodsLedgerResponse.model_validate(row)
    )
