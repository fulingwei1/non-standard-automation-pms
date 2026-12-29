# -*- coding: utf-8 -*-
"""
关账期硬锁守卫。

设计参考 ERPNext Fiscal Year / Accounting Period lock 与 Odoo account.lock_date：
已关闭期间禁止对业务日期落在该期间的单据做新增/修改/删除/倒签；
未建账期或状态为 OPEN/REOPENED/CLOSING_CHECK 时默认放行，避免破坏现有流程。
"""

from datetime import date, datetime
from typing import Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models.period_closing import AccountingPeriod

LOCKED_STATUSES = {"CLOSED"}
CLOSED_MSG = (
    "该会计期间已关账，禁止新增/修改/删除或倒签业务。"
    "请通过「跨期红冲/调整凭证」在当前开放期间处理。"
)


def has_table(db: Session, model) -> bool:
    try:
        return inspect(db.connection()).has_table(model.__tablename__)
    except Exception:
        return False


def _period_key(day) -> Optional[str]:
    if day is None:
        return None
    if isinstance(day, str):
        return day[:7]
    if isinstance(day, datetime):
        return day.strftime("%Y-%m")
    if isinstance(day, date):
        return day.strftime("%Y-%m")
    return None


class PeriodClosingGuardService:
    """可复用的关账硬锁服务。"""

    def __init__(self, db: Session):
        self.db = db

    def get_period(
        self, tenant_id: int, period: str, lock: bool = False
    ) -> Optional[AccountingPeriod]:
        if not tenant_id or not period or not has_table(self.db, AccountingPeriod):
            return None
        q = self.db.query(AccountingPeriod).filter_by(
            tenant_id=tenant_id, period=period
        )
        if lock:
            q = q.with_for_update().populate_existing()
        return q.first()

    def check(
        self, tenant_id: Optional[int], business_date, action: str = "write"
    ) -> Tuple[bool, Optional[str], Optional[str], str]:
        """
        校验业务日期是否允许写入。

        Returns:
            (allowed, period_key, status, message)
        """
        if not tenant_id or business_date is None:
            return True, None, None, "缺少租户或业务日期，默认放行"
        if not has_table(self.db, AccountingPeriod):
            return True, None, None, "关账表未安装，默认放行"

        key = _period_key(business_date)
        if not key:
            return True, None, None, "无法解析业务日期，默认放行"

        period = self.get_period(tenant_id, key)
        if period is None:
            return True, key, None, "未建账期，默认放行"
        if period.status in LOCKED_STATUSES:
            return False, key, period.status, CLOSED_MSG
        return True, key, period.status, "账期开放，允许操作"

    def ensure_open(self, tenant_id: Optional[int], business_date) -> None:
        """未建账期或账期开放时放行；CLOSED 时抛 409。"""
        allowed, _key, _status, message = self.check(tenant_id, business_date)
        if not allowed:
            raise HTTPException(status_code=409, detail=message)


def ensure_period_open(db: Session, tenant_id, business_date) -> None:
    """函数式入口，便于在现有写路径做最小挂钩。"""
    PeriodClosingGuardService(db).ensure_open(tenant_id, business_date)


@event.listens_for(Session, "before_flush")
def guard_closed_period(db: Session, context, instances):
    """ORM 层硬锁：覆盖工时/项目成本等高频单据。"""
    if db.info.get("period_closing_bypass"):
        return
    if not has_table(db, AccountingPeriod):
        return

    try:
        from app.models.timesheet import Timesheet
        from app.models.project import ProjectCost, FinancialProjectCost
        from app.models.rd_project import RdCost
    except Exception:
        return

    controlled = (Timesheet, ProjectCost, FinancialProjectCost, RdCost)
    dates = set()
    for row in db.new.union(db.deleted).union(db.dirty):
        if not isinstance(row, controlled):
            continue
        if row in db.dirty and not db.is_modified(row, include_collections=False):
            continue
        field = "work_date" if isinstance(row, Timesheet) else "cost_date"
        from app.core.middleware.tenant_middleware import get_current_tenant_id

        tid = getattr(row, "tenant_id", None) or get_current_tenant_id()
        state = inspect(row)
        old = list(state.attrs[field].history.deleted) if hasattr(state.attrs, field) else []
        for day in [getattr(row, field, None), *old]:
            key = _period_key(day)
            if tid and key:
                dates.add((tid, key))

    for tid, key in sorted(dates):
        status = (
            db.query(AccountingPeriod.status)
            .filter_by(tenant_id=tid, period=key)
            .with_for_update()
            .scalar()
        )
        if status in LOCKED_STATUSES:
            raise HTTPException(status_code=409, detail=CLOSED_MSG)
