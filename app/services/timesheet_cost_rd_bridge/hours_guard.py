# -*- coding: utf-8 -*-
"""单人单日客户项目 + 研发项目合计工时上限校验。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.timesheet import Timesheet

from .money import HARD_DAILY_LIMIT, WARN_DAILY_LIMIT, hours_value


ACTIVE_STATUSES = ("DRAFT", "SUBMITTED", "APPROVED")


def _day_total(
    db: Session,
    tenant_id: int,
    user_id: int,
    work_date: date,
    exclude_id: Optional[int] = None,
) -> Decimal:
    q = db.query(func.coalesce(func.sum(Timesheet.hours), 0)).filter(
        Timesheet.tenant_id == tenant_id,
        Timesheet.user_id == user_id,
        Timesheet.work_date == work_date,
        Timesheet.status.in_(ACTIVE_STATUSES),
    )
    if exclude_id:
        q = q.filter(Timesheet.id != exclude_id)
    return hours_value(q.scalar() or 0)


def check_daily_hours(
    db: Session,
    tenant_id: int,
    user_id: int,
    work_date: date,
    extra_hours: Decimal = Decimal("0"),
    exclude_id: Optional[int] = None,
    *,
    hard_block: bool = True,
) -> Dict[str, Any]:
    """校验单日合计工时。默认 24h 硬上限，超 12h 预警。"""
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    current = _day_total(db, tenant_id, user_id, work_date, exclude_id)
    total = hours_value(current + hours_value(extra_hours or 0))
    warning = total > WARN_DAILY_LIMIT
    blocked = total > HARD_DAILY_LIMIT
    if hard_block and blocked:
        raise HTTPException(
            422,
            f"单人单日客户+研发合计工时 {total} 超过硬上限 {HARD_DAILY_LIMIT}，禁止重复填报",
        )
    return {
        "user_id": user_id,
        "work_date": work_date.isoformat(),
        "current_hours": current,
        "total_hours": total,
        "warn_limit": WARN_DAILY_LIMIT,
        "hard_limit": HARD_DAILY_LIMIT,
        "warning": warning,
        "blocked": blocked,
    }


def list_overload_alerts(
    db: Session,
    tenant_id: int,
    start: date,
    end: date,
) -> List[Dict[str, Any]]:
    """列出超 12 小时预警与超 24 小时违规。"""
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    rows = (
        db.query(
            Timesheet.user_id,
            Timesheet.user_name,
            Timesheet.work_date,
            func.sum(Timesheet.hours).label("total_hours"),
        )
        .filter(
            Timesheet.tenant_id == tenant_id,
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
            Timesheet.status.in_(ACTIVE_STATUSES),
        )
        .group_by(Timesheet.user_id, Timesheet.user_name, Timesheet.work_date)
        .having(func.sum(Timesheet.hours) > WARN_DAILY_LIMIT)
        .order_by(Timesheet.work_date.desc(), Timesheet.user_id)
        .all()
    )
    result = []
    for user_id, user_name, work_date, total in rows:
        hours = hours_value(total)
        result.append(
            {
                "user_id": user_id,
                "user_name": user_name,
                "work_date": work_date.isoformat(),
                "total_hours": hours,
                "level": "HARD" if hours > HARD_DAILY_LIMIT else "WARN",
            }
        )
    return result
