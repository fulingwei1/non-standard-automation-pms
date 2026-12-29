# -*- coding: utf-8 -*-
"""联动门面：审批钩子与页面 API 共用入口。"""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from .hours_guard import check_daily_hours, list_overload_alerts
from .monthly import export_ipo_csv, monthly_allocation
from .posting import list_unposted, post_on_approval, reverse_on_void, sync_unposted
from .rates import list_burden_rates, resolve_burden_rate, upsert_burden_rate


def on_timesheet_approved(
    db: Session, timesheet_id: int, tenant_id: Optional[int] = None, actor_id: Optional[int] = None
) -> Dict[str, Any]:
    """审批适配器钩子：通过后自动入账。"""
    return post_on_approval(db, timesheet_id, tenant_id=tenant_id, actor_id=actor_id)


def on_timesheet_voided(
    db: Session,
    timesheet_id: int,
    tenant_id: Optional[int] = None,
    actor_id: Optional[int] = None,
    remark: Optional[str] = None,
) -> Dict[str, Any]:
    """驳回/反审/作废钩子：红字冲销。"""
    return reverse_on_void(
        db, timesheet_id, tenant_id=tenant_id, actor_id=actor_id, remark=remark
    )


__all__ = [
    "post_on_approval",
    "reverse_on_void",
    "sync_unposted",
    "list_unposted",
    "monthly_allocation",
    "export_ipo_csv",
    "list_overload_alerts",
    "upsert_burden_rate",
    "list_burden_rates",
    "resolve_burden_rate",
    "check_daily_hours",
    "on_timesheet_approved",
    "on_timesheet_voided",
]
