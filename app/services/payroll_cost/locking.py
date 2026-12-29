"""按公司与月份锁定工时来源及成本记录。旧库未安装迁移时仍可使用原有非月结功能。"""

from datetime import date, datetime
from fastapi import HTTPException
from sqlalchemy import inspect, event
from sqlalchemy.orm import Session
from app.models.payroll_cost import PayrollPeriod, CostOrigin, LaborTimeLink
from app.models.timesheet import Timesheet
from app.models.project import ProjectCost, FinancialProjectCost
from app.models.rd_project import RdCost

LOCKED = {"CLOSED", "REVERSING"}
CONTROLLED = {
    "PAYROLL",
    "PAYROLL_REV",
    "LABOR_COST",
    "FINANCIAL_IMPORT",
    "SHARED_COST",
    "ALLOCATED",
    "ALLOCATION_OUT",
}


def has_table(db, model):
    return inspect(db.connection()).has_table(model.__tablename__)


def month_state(db, tid, day, lock=False):
    if not tid or day is None:
        return None
    key = day if isinstance(day, str) else day.strftime("%Y-%m")
    q = db.query(PayrollPeriod).filter_by(tenant_id=tid, period=key)
    if lock:
        q = q.with_for_update().populate_existing()
    return q.first()


def ensure_open(db, tid, day):
    if not tid or not day or not has_table(db, PayrollPeriod):
        # 兼容：人工月结表缺失时仍走财务关账硬锁（未建账期默认放行）
        from app.services.period_closing.guard import ensure_period_open
        ensure_period_open(db, tid, day)
        return
    period = month_state(db, tid, day, lock=True)
    if period and period.status in LOCKED:
        raise HTTPException(409, "该月已经关账，须由财务申请并经独立复核冲销")
    # 最小挂钩：公司级财务关账硬锁（OPEN/未建账期默认放行）
    from app.services.period_closing.guard import ensure_period_open
    ensure_period_open(db, tid, day)


def claim(db, tid, origin, fp, uid=None):
    row = (
        db.query(CostOrigin)
        .filter_by(tenant_id=tid, origin=origin)
        .with_for_update()
        .first()
    )
    if row:
        if row.fingerprint != fp:
            raise HTTPException(409, "同一原单已按不同内容归集，请核对原记录")
        return row, False
    row = CostOrigin(tenant_id=tid, origin=origin, fingerprint=fp, actor_id=uid)
    db.add(row)
    db.flush()
    return row, True


@event.listens_for(Session, "before_flush")
def guard_period(db, context, instances):
    if db.info.get("posting_labor"):
        return
    dates = set()
    for row in db.new.union(db.deleted).union(db.dirty):
        if isinstance(row, LaborTimeLink):
            ts = db.get(Timesheet, row.timesheet_id)
            if not ts or row.tenant_id != ts.tenant_id:
                raise HTTPException(409, "关联工时单归属异常")
            if ts.work_date:
                dates.add((ts.tenant_id, ts.work_date.strftime("%Y-%m")))
            continue
        if not isinstance(row, (Timesheet, ProjectCost, FinancialProjectCost, RdCost)):
            continue
        if row in db.dirty and not db.is_modified(row, include_collections=False):
            continue
        field = "work_date" if isinstance(row, Timesheet) else "cost_date"
        if getattr(row, "source_type", None) in ("PAYROLL", "PAYROLL_REV"):
            raise HTTPException(409, "月结分录只能通过原批次冲销")
        state = inspect(row)
        from app.core.middleware.tenant_middleware import get_current_tenant_id

        tid = row.tenant_id or get_current_tenant_id()
        if not tid and isinstance(row, Timesheet):
            from app.models.user import User

            tid = db.query(User.tenant_id).filter_by(id=row.user_id).scalar()
        if not tid and isinstance(row, (ProjectCost, FinancialProjectCost)):
            from app.models.project import Project

            tid = db.query(Project.tenant_id).filter_by(id=row.project_id).scalar()
        if not tid and isinstance(row, RdCost):
            from app.models.rd_project import RdProject

            tid = db.query(RdProject.tenant_id).filter_by(id=row.rd_project_id).scalar()
        if (
            row not in db.new
            and hasattr(row, "source_type")
            and state.attrs.source_type.history.has_changes()
        ):
            original = (
                db.connection()
                .execute(
                    row.__table__.select()
                    .with_only_columns(type(row).source_type)
                    .where(type(row).id == row.id)
                )
                .scalar()
            )
            if original in ("PAYROLL", "PAYROLL_REV"):
                raise HTTPException(409, "不得追改薪酬分录的原始来源")
        if row not in db.new and state.attrs.tenant_id.history.has_changes():
            before = (
                db.connection()
                .execute(
                    row.__table__.select()
                    .with_only_columns(type(row).tenant_id)
                    .where(type(row).id == row.id)
                )
                .scalar()
            )
            if before and before != row.tenant_id:
                raise HTTPException(409, "成本与工时原单禁止变更所属公司")
        old = list(state.attrs[field].history.deleted)
        if row not in db.new and state.attrs[field].history.has_changes() and not old:
            stored = (
                db.connection()
                .execute(
                    row.__table__.select()
                    .with_only_columns(getattr(type(row), field))
                    .where(type(row).id == row.id)
                )
                .scalar()
            )
            old.append(stored)
        if (
            row in db.deleted
            and isinstance(row, Timesheet)
            and has_table(db, LaborTimeLink)
        ):
            db.query(LaborTimeLink).filter_by(timesheet_id=row.id).delete(
                synchronize_session=False
            )
        for day in [getattr(row, field), *old]:
            if tid and isinstance(day, (date, datetime)):
                dates.add((tid, day.strftime("%Y-%m")))
    if dates and has_table(db, PayrollPeriod):
        for tid, key in sorted(dates):
            # 不刷新同一事务中其他待写的实体。
            status = (
                db.query(PayrollPeriod.status)
                .filter_by(tenant_id=tid, period=key)
                .with_for_update()
                .scalar()
            )
            if status in LOCKED:
                raise HTTPException(409, "该月已关账，禁止追改原工时、研发及项目费用")
