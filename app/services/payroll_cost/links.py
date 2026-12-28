"""可核实的工单、机台、出勤区间。项目任务编号和生产工单编号是两个独立编号。"""

from datetime import time
from fastapi import HTTPException
from app.models.payroll_cost import LaborTimeLink
from app.models.production.work_order import WorkOrder
from app.models.production.worker import Worker
from app.models.project import Machine
from app.models.timesheet import Timesheet
from .locking import has_table
from .rules import cents


def timespan(start, end, hours):
    if not (start or end):
        return None
    if not start or not end:
        raise ValueError("开始与结束时间须同时填写")

    def minutes(v):
        if v == "24:00":
            return 1440
        t = time.fromisoformat(v)
        if v != t.strftime("%H:%M"):
            raise ValueError("请使用时分格式")
        return t.hour * 60 + t.minute

    a, b = map(minutes, (start, end))
    if b <= a or ((b - a) * 100 + 30) // 60 != cents(hours):
        raise ValueError("起止时间与登记工时不符，跨天请拆为两条")
    return a, b


def for_rows(db, rows, tid):
    ids = [t.id for t in rows if t.id]
    if not ids or not has_table(db, LaborTimeLink):
        return {}
    result = {}
    for i in range(0, len(ids), 500):
        records = db.query(LaborTimeLink).filter(
            LaborTimeLink.tenant_id == tid,
            LaborTimeLink.timesheet_id.in_(ids[i : i + 500]),
        )
        result.update({v.timesheet_id: v for v in records})
    return result


def validate_order(db, tid, uid, project_id, oid, mid):
    if oid:
        order = (
            db.query(WorkOrder)
            .filter_by(tenant_id=tid, id=oid, project_id=project_id)
            .first()
        )
        if (
            not order
            or not project_id
            or (mid and order.machine_id and mid != order.machine_id)
            or order.status in ("CANCELLED", "VOID")
        ):
            raise ValueError("工单与项目或机台不一致，或工单已失效")
        if (
            order.assigned_to
            and not db.query(Worker.id)
            .filter_by(tenant_id=tid, id=order.assigned_to, user_id=uid)
            .first()
        ):
            raise ValueError("工单与报工人不匹配")
        mid = mid or order.machine_id
    if mid and (
        not project_id
        or not db.query(Machine.id)
        .filter_by(tenant_id=tid, project_id=project_id, id=mid)
        .first()
    ):
        raise ValueError("机台不属于当前项目")
    return mid


def attach(db, ts, row):
    if not (
        row.machine_id
        or row.work_order_id
        or row.start_at
        or row.end_at
        or row.reference
    ):
        return ts
    if not ts.tenant_id or not has_table(db, LaborTimeLink):
        raise HTTPException(503, "请先安装人工核算增量表")
    try:
        mid = validate_order(
            db,
            ts.tenant_id,
            ts.user_id,
            ts.project_id,
            row.work_order_id,
            row.machine_id,
        )
        span = timespan(row.start_at, row.end_at, ts.hours)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if span:
        previous = (
            db.query(LaborTimeLink)
            .join(Timesheet, Timesheet.id == LaborTimeLink.timesheet_id)
            .filter(
                LaborTimeLink.tenant_id == ts.tenant_id,
                Timesheet.user_id == ts.user_id,
                Timesheet.work_date == ts.work_date,
                Timesheet.status.notin_(["REJECTED", "CANCELLED"]),
                LaborTimeLink.start_at < row.end_at,
                LaborTimeLink.end_at > row.start_at,
            )
            .first()
        )
        if previous:
            raise HTTPException(409, "与已记录的工时时段重叠，请核对原单")
    db.add(ts)
    db.flush()
    db.add(
        LaborTimeLink(
            tenant_id=ts.tenant_id,
            timesheet_id=ts.id,
            machine_id=mid,
            work_order_id=row.work_order_id,
            start_at=row.start_at,
            end_at=row.end_at,
            reference=row.reference,
        )
    )
    return ts


def fields(link):
    return {
        k: getattr(link, k, None)
        for k in ("machine_id", "work_order_id", "start_at", "end_at", "reference")
    }


def check_edit(db, row, day, hours):
    link = for_rows(db, [row], row.tenant_id).get(row.id)
    if link and link.start_at and (row.hours != hours or row.work_date != day):
        raise HTTPException(409, "该行已绑定起止时间，请删除草稿并按实际区间重新填报")
