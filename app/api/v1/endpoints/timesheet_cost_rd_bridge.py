# -*- coding: utf-8 -*-
"""工时成本与研发归集联动 API。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api import deps
from app.common.date_range import get_month_range_by_ym
from app.core import security
from app.models.timesheet_cost_rd_bridge import LaborBurdenRate, TimesheetCostLedger
from app.models.user import User
from app.services import timesheet_cost_rd_bridge as bridge

router = APIRouter(
    prefix="/timesheet-cost-rd-bridge",
    tags=["工时成本研发归集联动"],
    dependencies=[
        Depends(security.require_permission("cost:manage")),
        Depends(deps.require_module("cost-finance")),
    ],
)


def _tenant(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    return user.tenant_id


class BurdenRateIn(BaseModel):
    id: Optional[int] = None
    scope_type: str
    user_id: Optional[int] = None
    position_id: Optional[int] = None
    job_level_id: Optional[int] = None
    base_hourly_rate: Decimal
    burden_factor: Decimal = Decimal("1.0000")
    effective_from: date
    effective_to: Optional[date] = None
    is_active: bool = True
    remark: Optional[str] = None


class BurdenRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: int
    scope_type: str
    user_id: Optional[int]
    position_id: Optional[int]
    job_level_id: Optional[int]
    base_hourly_rate: Decimal
    burden_factor: Decimal
    effective_from: date
    effective_to: Optional[date]
    is_active: bool
    remark: Optional[str]


class VoidIn(BaseModel):
    remark: Optional[str] = Field(None, max_length=500)


@router.get("/rates", response_model=List[BurdenRateOut])
def get_rates(
    scope_type: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    return bridge.list_burden_rates(db, _tenant(user), scope_type)


@router.post("/rates", response_model=BurdenRateOut)
def save_rate(
    body: BurdenRateIn,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    row = bridge.upsert_burden_rate(db, _tenant(user), body.model_dump(), user.id)
    db.commit()
    db.refresh(row)
    return row


@router.get("/monthly")
def monthly_overview(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    return bridge.monthly_allocation(db, _tenant(user), period)


@router.get("/unposted")
def unposted_timesheets(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    from app.services.timesheet_cost_rd_bridge.posting import list_unposted

    items = list_unposted(db, _tenant(user), period)
    return {"period": period, "count": len(items), "items": items}


@router.post("/sync-unposted")
def sync_unposted(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    result = bridge.sync_unposted(db, _tenant(user), period, actor_id=user.id)
    db.commit()
    return result


@router.post("/post/{timesheet_id}")
def post_one(
    timesheet_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    result = bridge.post_on_approval(
        db, timesheet_id, tenant_id=_tenant(user), actor_id=user.id
    )
    db.commit()
    return result


@router.post("/void/{timesheet_id}")
def void_one(
    timesheet_id: int,
    body: VoidIn = VoidIn(),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    result = bridge.reverse_on_void(
        db,
        timesheet_id,
        tenant_id=_tenant(user),
        actor_id=user.id,
        remark=body.remark,
    )
    db.commit()
    return result


@router.get("/alerts")
def overload_alerts(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    year, month = map(int, period.split("-"))
    start, end = get_month_range_by_ym(year, month)
    items = bridge.list_overload_alerts(db, _tenant(user), start, end)
    return {"period": period, "count": len(items), "items": items}


@router.get("/export.csv")
def export_csv(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    content = bridge.export_ipo_csv(db, _tenant(user), period)
    filename = f"ipo-rd-labor-{period}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/ledger")
def ledger_list(
    period: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
) -> Dict[str, Any]:
    year, month = map(int, period.split("-"))
    start, end = get_month_range_by_ym(year, month)
    tid = _tenant(user)
    rows = (
        db.query(TimesheetCostLedger)
        .filter(
            TimesheetCostLedger.tenant_id == tid,
            TimesheetCostLedger.work_date >= start,
            TimesheetCostLedger.work_date <= end,
        )
        .order_by(TimesheetCostLedger.id.desc())
        .all()
    )
    return {
        "period": period,
        "count": len(rows),
        "items": [
            {
                "id": r.id,
                "timesheet_id": r.timesheet_id,
                "entry_kind": r.entry_kind,
                "destination": r.destination,
                "amount": r.amount,
                "hours": r.hours,
                "status": r.status,
                "work_date": r.work_date.isoformat(),
                "user_id": r.user_id,
            }
            for r in rows
        ],
    }


# silence unused import for ghost-table write evidence via rate create path
_ = LaborBurdenRate
