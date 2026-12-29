# -*- coding: utf-8 -*-
"""质保边界与售后备件盈利工作台 API。"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.user import User
from app.models.warranty_spare_profit import EquipmentWarrantyLedger
from app.schemas.warranty_spare_profit import (
    ChargeBoundaryOut,
    ChargeBoundaryRequest,
    ConvertReminderIn,
    EquipmentWarrantyOut,
    FollowReminderIn,
    PaymentIn,
    QuoteCreate,
    QuoteOut,
    ReminderOut,
    SyncProjectWarrantiesRequest,
    WearPartCreate,
    WearPartOut,
)
from app.services.after_sales.equipment_warranty_service import EquipmentWarrantyService
from app.services.after_sales.paid_quote_service import PaidQuoteService
from app.services.after_sales.profit_dashboard_service import ProfitDashboardService
from app.services.after_sales.wear_part_service import WearPartService

router = APIRouter(
    prefix="/warranty-spare-parts",
    tags=["质保边界与售后备件盈利"],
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


# ---------- 设备质保台账 ----------


@router.get("/equipment-warranties", response_model=dict)
def list_equipment_warranties(
    status: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    customer_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = EquipmentWarrantyService(db, _tid(current_user))
    svc.refresh_all()
    q = db.query(EquipmentWarrantyLedger).filter(
        EquipmentWarrantyLedger.tenant_id == _tid(current_user),
        EquipmentWarrantyLedger.is_active.is_(True),
    )
    if status:
        q = q.filter(EquipmentWarrantyLedger.status == status)
    if project_id:
        q = q.filter(EquipmentWarrantyLedger.project_id == project_id)
    if customer_id:
        q = q.filter(EquipmentWarrantyLedger.customer_id == customer_id)
    total = q.count()
    rows = apply_pagination(
        q.order_by(EquipmentWarrantyLedger.warranty_end.asc()),
        pagination.offset,
        pagination.limit,
    ).all()
    db.commit()
    return pagination.to_response(
        [EquipmentWarrantyOut.model_validate(r).model_dump() for r in rows],
        total,
    )


@router.post("/projects/{project_id}/sync-warranties", response_model=dict)
def sync_project_warranties(
    project_id: int,
    body: SyncProjectWarrantiesRequest = SyncProjectWarrantiesRequest(),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:write")),
):
    svc = EquipmentWarrantyService(db, _tid(current_user))
    ledgers = _call(svc.sync_project_machines, project_id, as_of=body.as_of)
    db.commit()
    return {
        "project_id": project_id,
        "synced": len(ledgers),
        "items": [EquipmentWarrantyOut.model_validate(x).model_dump() for x in ledgers],
    }


@router.post("/charge-boundary", response_model=ChargeBoundaryOut)
def evaluate_charge_boundary(
    body: ChargeBoundaryRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = EquipmentWarrantyService(db, _tid(current_user))
    result = _call(
        svc.evaluate_ticket_boundary,
        machine_id=body.machine_id,
        project_id=body.project_id,
        problem_type=body.problem_type,
        is_consumable=body.is_consumable,
        as_of=body.as_of,
    )
    db.commit()
    return result


# ---------- 有偿报价 ----------


@router.get("/quotes", response_model=dict)
def list_quotes(
    status: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    customer_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    rows = svc.list_quotes(status=status, project_id=project_id, customer_id=customer_id)
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response(
        [QuoteOut.model_validate(r).model_dump() for r in page_rows],
        total,
    )


@router.post("/quotes", response_model=QuoteOut)
def create_quote(
    body: QuoteCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    data = body.model_dump(exclude={"lines"})
    lines = [line.model_dump() for line in body.lines]
    quote = _call(svc.create_quote, data, lines, created_by=current_user.id)
    db.commit()
    db.refresh(quote)
    return QuoteOut.model_validate(quote)


@router.get("/quotes/{quote_id}", response_model=QuoteOut)
def get_quote(
    quote_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    quote = _call(svc.get, quote_id)
    return QuoteOut.model_validate(quote)


@router.post("/quotes/{quote_id}/send", response_model=QuoteOut)
def send_quote(
    quote_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    quote = _call(svc.send, quote_id)
    db.commit()
    db.refresh(quote)
    return QuoteOut.model_validate(quote)


@router.post("/quotes/{quote_id}/confirm", response_model=QuoteOut)
def confirm_quote(
    quote_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    quote = _call(svc.confirm, quote_id)
    db.commit()
    db.refresh(quote)
    return QuoteOut.model_validate(quote)


@router.post("/quotes/{quote_id}/fulfill", response_model=QuoteOut)
def fulfill_quote(
    quote_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    quote = _call(svc.fulfill, quote_id, actor_id=current_user.id)
    db.commit()
    db.refresh(quote)
    return QuoteOut.model_validate(quote)


@router.post("/quotes/{quote_id}/payments", response_model=QuoteOut)
def record_payment(
    quote_id: int,
    body: PaymentIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = PaidQuoteService(db, _tid(current_user))
    quote = _call(svc.record_payment, quote_id, body.amount, actor_id=current_user.id)
    db.commit()
    db.refresh(quote)
    return QuoteOut.model_validate(quote)


# ---------- 易损件 ----------


@router.get("/wear-parts", response_model=dict)
def list_wear_parts(
    machine_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    due_within_days: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = WearPartService(db, _tid(current_user))
    rows = svc.list_parts(
        machine_id=machine_id,
        project_id=project_id,
        due_within_days=due_within_days,
    )
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response(
        [WearPartOut.model_validate(r).model_dump() for r in page_rows],
        total,
    )


@router.post("/wear-parts", response_model=WearPartOut)
def create_wear_part(
    body: WearPartCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:write")),
):
    svc = WearPartService(db, _tid(current_user))
    part = _call(svc.create_part, body.model_dump())
    db.commit()
    db.refresh(part)
    return WearPartOut.model_validate(part)


@router.post("/wear-parts/{part_id}/replaced", response_model=WearPartOut)
def mark_wear_part_replaced(
    part_id: int,
    replaced_at: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:write")),
):
    svc = WearPartService(db, _tid(current_user))
    part = _call(svc.mark_replaced, part_id, replaced_at=replaced_at)
    db.commit()
    db.refresh(part)
    return WearPartOut.model_validate(part)


@router.post("/wear-parts/reminders/generate", response_model=dict)
def generate_wear_reminders(
    as_of: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:write")),
):
    svc = WearPartService(db, _tid(current_user))
    created = svc.generate_reminders(as_of=as_of)
    db.commit()
    return {
        "created": len(created),
        "items": [ReminderOut.model_validate(r).model_dump() for r in created],
    }


@router.get("/wear-parts/reminders", response_model=dict)
def list_wear_reminders(
    status: Optional[str] = Query(None),
    customer_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:read")),
):
    svc = WearPartService(db, _tid(current_user))
    rows = svc.list_reminders(
        status=status, customer_id=customer_id, project_id=project_id
    )
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return pagination.to_response(
        [ReminderOut.model_validate(r).model_dump() for r in page_rows],
        total,
    )


@router.post("/wear-parts/reminders/{reminder_id}/follow", response_model=ReminderOut)
def follow_reminder(
    reminder_id: int,
    body: FollowReminderIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:write")),
):
    svc = WearPartService(db, _tid(current_user))
    reminder = _call(
        svc.follow_reminder,
        reminder_id,
        actor_id=current_user.id,
        note=body.note,
    )
    db.commit()
    db.refresh(reminder)
    return ReminderOut.model_validate(reminder)


@router.post("/wear-parts/reminders/{reminder_id}/convert", response_model=ReminderOut)
def convert_reminder(
    reminder_id: int,
    body: ConvertReminderIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:quote")),
):
    svc = WearPartService(db, _tid(current_user))
    reminder = _call(svc.convert_reminder, reminder_id, body.quote_id)
    db.commit()
    db.refresh(reminder)
    return ReminderOut.model_validate(reminder)


# ---------- 盈亏看板 ----------


@router.get("/dashboard", response_model=dict)
def profit_dashboard(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    customer_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("warranty_spare:dashboard")),
):
    svc = ProfitDashboardService(db, _tid(current_user))
    return svc.summary(
        date_from=date_from,
        date_to=date_to,
        customer_id=customer_id,
        project_id=project_id,
    )
