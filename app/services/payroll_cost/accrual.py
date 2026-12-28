"""工时归集唯一入口。经审批工时逐行取发生日费率，月结版本优先。"""

from decimal import Decimal
from fastapi import HTTPException
from app.models.project import Project, ProjectCost, FinancialProjectCost
from app.models.rd_project import RdProject, RdCost
from app.models.user import User
from app.models.payroll_cost import PayrollPeriod, CostOrigin
from app.models.production.work_order import WorkOrder
from app.models.production.worker import Worker
from app.models.timesheet import Timesheet
from app.services.hourly_rate_service import HourlyRateService
from .rules import RATE, money
from .links import for_rows
from .posting import rd_labor_type, rd_total
from .locking import has_table, LOCKED, ensure_open
from .rules import digest


def estimate(db, ts, *, prices=None):
    """日级试算不替代财务核定薪酬。缺失费率、类型明确标记，绝不默认月结。"""
    kind = ts.overtime_type
    if kind not in RATE:
        raise ValueError(f"工时 {ts.id} 缺少有效工时类型")
    if ts.hours is None or not 0 < ts.hours <= 24:
        raise ValueError(f"工时 {ts.id} 时长异常")
    key = (ts.user_id, ts.work_date)
    if prices is not None and key in prices:
        resolved = prices[key]
    else:
        staff = db.query(User).filter_by(id=ts.user_id).first()
        if ts.tenant_id and (not staff or staff.tenant_id != ts.tenant_id):
            raise ValueError(f"工时 {ts.id} 的员工归属不一致")
        resolved = HourlyRateService.get_user_hourly_rate_detail(
            db, ts.user_id, ts.work_date
        )
        if prices is not None:
            prices[key] = resolved
    rate = resolved.hourly_rate
    if rate is None or rate <= 0:
        raise ValueError(f"工时 {ts.id} 未提供有效费率")
    return (
        money(ts.hours * rate * RATE[kind]),
        rate,
        resolved.is_fallback
        or (ts.tenant_id is not None and resolved.source != "用户配置"),
    )


def cost_for_hours(db, timesheets):
    total = Decimal("0")
    by_user = set()
    hours = Decimal("0")
    fallbacks = []
    for row in timesheets:
        amount, rate, fallback = estimate(db, row)
        hours += row.hours
        by_user.add(row.user_id)
        total += amount
        if fallback:
            fallbacks.append(row.id)
    return dict(
        total_hours=hours, total_cost=total, users=len(by_user), fallback_ids=fallbacks
    )


def _origin(db, ts, kind):
    if not ts.tenant_id or not has_table(db, CostOrigin):
        return None
    code = f"TIME:{ts.id}"
    current = (
        db.query(CostOrigin)
        .filter_by(tenant_id=ts.tenant_id, origin=code)
        .with_for_update()
        .first()
    )
    fp = digest([kind, ts.user_id, ts.rd_project_id or ts.project_id, ts.work_date])
    if current:
        if current.fingerprint != fp:
            raise HTTPException(409, "工时来源的去向或日期已变化，请先核对原记录")
    else:
        current = CostOrigin(tenant_id=ts.tenant_id, origin=code, fingerprint=fp)
        db.add(current)
        db.flush()
    return current


def _locked(db, tid):
    if not tid or not has_table(db, PayrollPeriod):
        return set()
    return {
        item[0]
        for item in db.query(PayrollPeriod.period).filter(
            PayrollPeriod.tenant_id == tid, PayrollPeriod.status.in_(LOCKED)
        )
    }


def overlapping_work_order(db, order):
    if not order.assigned_to or order.task_type in ("SUBCONTRACT", "OUTSOURCE"):
        return False
    worker = db.get(Worker, order.assigned_to)
    if not worker or not worker.user_id:
        return False
    day = order.actual_end_time.date() if order.actual_end_time else order.plan_end_date
    q = db.query(Timesheet).filter(
        Timesheet.user_id == worker.user_id,
        Timesheet.project_id == order.project_id,
        Timesheet.status == "APPROVED",
        Timesheet.tenant_id == order.tenant_id,
    )
    # 生产工人有员工身份时，工时单为直接人工唯一来源。未完成对账的仅用于计划估算。
    # task_id 可能属于项目计划或派工单，不能当作生产工单 ID。
    from app.models.payroll_cost import LaborTimeLink

    if (
        has_table(db, LaborTimeLink)
        and q.join(LaborTimeLink, LaborTimeLink.timesheet_id == Timesheet.id)
        .filter(
            LaborTimeLink.work_order_id == order.id,
            LaborTimeLink.tenant_id == order.tenant_id,
        )
        .first()
    ):
        return True
    return (
        q.filter(
            Timesheet.work_date == day,
            Timesheet.task_name == order.task_name,
            Timesheet.hours == order.actual_hours,
        ).first()
        is not None
    )


def _cover_work_order(db, ts, link=None):
    # 同人、同项目、同日或明确对应的工单不再重复计作人工。
    orders = (
        db.query(WorkOrder)
        .join(Worker, Worker.id == WorkOrder.assigned_to)
        .filter(
            Worker.user_id == ts.user_id,
            WorkOrder.project_id == ts.project_id,
            WorkOrder.tenant_id == ts.tenant_id,
            WorkOrder.task_type.notin_(["SUBCONTRACT", "OUTSOURCE"]),
        )
        .all()
    )
    for o in orders:
        day = o.actual_end_time.date() if o.actual_end_time else o.plan_end_date
        if (not link or link.work_order_id != o.id) and not (
            ts.work_date == day
            and ts.task_name == o.task_name
            and ts.hours == o.actual_hours
        ):
            continue
        pc = (
            db.query(ProjectCost)
            .filter_by(
                project_id=o.project_id, source_type="WORK_ORDER", source_id=o.id
            )
            .first()
        )
        if pc and pc.cost_basis == "ACTUAL":
            pc.cost_basis = "REPLACED"


def project_time(
    db, project_id, created_by=None, start_date=None, end_date=None, recalculate=False
):
    from app.services.cost.cost_basis import sync_project_actual_cost

    project = db.query(Project).filter_by(id=project_id).with_for_update().first()
    info = dict(
        costs=[],
        total_hours=Decimal(0),
        total_amount=Decimal(0),
        user_count=0,
        created_count=0,
        updated_count=0,
        fallback_ids=[],
        locked=0,
    )
    if not project:
        return info
    if start_date and end_date and start_date > end_date:
        raise ValueError("起止日期不符")
    q = db.query(Timesheet).filter(
        Timesheet.project_id == project_id,
        Timesheet.rd_project_id.is_(None),
        Timesheet.tenant_id == project.tenant_id,
        Timesheet.status == "APPROVED",
    )
    if start_date:
        q = q.filter(Timesheet.work_date >= start_date)
    if end_date:
        q = q.filter(Timesheet.work_date <= end_date)
    rows = q.order_by(Timesheet.work_date, Timesheet.id).all()
    locked = _locked(db, project.tenant_id)
    links = for_rows(db, rows, project.tenant_id)
    existing = (
        db.query(ProjectCost)
        .filter_by(project_id=project_id, source_type="LABOR_COST")
        .all()
    )
    prior = {}
    for cost in existing:
        if cost.cost_basis == "REPLACED":
            continue
        if not (cost.source_no or "").startswith("TS#"):
            if rows and any(row.user_id == cost.source_id for row in rows):
                raise HTTPException(
                    409, "有旧版跨期人工汇总，需按原始工时核对拆分，禁止叠加"
                )
            continue
        if cost.source_no in prior:
            raise HTTPException(409, "同一工时有多条成本，请先复核")
        prior[cost.source_no] = cost
    staff = set()
    keys = [str(t.id) for t in rows]
    installed = bool(project.tenant_id and has_table(db, CostOrigin))
    marks = {}
    if installed:
        for offset in range(0, len(keys), 500):
            ids = keys[offset : offset + 500]
            if (
                db.query(FinancialProjectCost.id)
                .filter(
                    FinancialProjectCost.tenant_id == project.tenant_id,
                    FinancialProjectCost.source_type == "TIMESHEET",
                    FinancialProjectCost.source_no.in_(ids),
                )
                .first()
            ):
                raise HTTPException(
                    409, "存在旧版财务工时入账，请先核实原单，禁止重复归集"
                )
            marks.update(
                {
                    m.origin: m
                    for m in db.query(CostOrigin)
                    .filter(
                        CostOrigin.tenant_id == project.tenant_id,
                        CostOrigin.origin.in_(["TIME:" + n for n in ids]),
                    )
                    .with_for_update()
                }
            )
    has_work_orders = bool(
        rows
        and db.query(WorkOrder.id)
        .filter_by(project_id=project_id, tenant_id=project.tenant_id)
        .first()
    )
    pending = []
    prices = {}
    for ts in rows:
        if ts.work_date.strftime("%Y-%m") in locked:
            info["locked"] += 1
            continue
        key = f"TS#{ts.id}"
        cost = prior.get(key)
        marker = None
        if installed:
            code = f"TIME:{ts.id}"
            fp = digest(["P", ts.user_id, ts.project_id, ts.work_date])
            marker = marks.get(code)
            if marker is not None and marker.fingerprint != fp:
                raise HTTPException(409, "工时来源的去向或日期已变化，请先核对原记录")
            if not marker:
                marker = CostOrigin(tenant_id=ts.tenant_id, origin=code, fingerprint=fp)
                db.add(marker)
        amount, _, fallback = estimate(db, ts, prices=prices)
        if has_work_orders:
            _cover_work_order(db, ts, links.get(ts.id))
        if not cost:
            cost = ProjectCost(
                tenant_id=project.tenant_id,
                project_id=project_id,
                source_type="LABOR_COST",
                source_module="TIMESHEET",
                source_id=ts.user_id,
                source_no=key,
                created_by=created_by,
                cost_type="LABOR",
                cost_category="LABOR",
            )
            db.add(cost)
            info["created_count"] += 1
        else:
            info["updated_count"] += 1
        cost.cost_date = ts.work_date
        cost.machine_id = links[ts.id].machine_id if ts.id in links else None
        cost.cost_basis = "PLAN" if fallback and ts.tenant_id else "ACTUAL"
        cost.amount = amount
        cost.tax_amount = Decimal(0)
        cost.description = "工时试算 · " + (
            "默认费率待核" if fallback else "按发生日费率"
        )
        if fallback:
            info["fallback_ids"].append(ts.id)
        if marker is not None:
            pending.append((marker, cost))
        info["costs"].append(cost)
        info["total_hours"] += ts.hours
        info["total_amount"] += amount
        staff.add(ts.user_id)
    if pending:
        db.flush()
        for m, cost in pending:
            m.record_id = cost.id
    if recalculate:
        active = {f"TS#{row.id}" for row in rows}
        for key, old in prior.items():
            if (
                key in active
                or not old.cost_date
                or old.cost_date.strftime("%Y-%m") in locked
            ):
                continue
            if (
                start_date
                and old.cost_date < start_date
                or end_date
                and old.cost_date > end_date
            ):
                continue
            old.cost_basis = "REPLACED"
    info["user_count"] = len(staff)
    if info["costs"] or recalculate:
        sync_project_actual_cost(db, project_id)
    return info


def research_time(db, ts):
    if not ts.rd_project_id or ts.status != "APPROVED":
        raise ValueError("仅处理已审批的研发工时")
    ensure_open(db, ts.tenant_id, ts.work_date)
    rd = (
        db.query(RdProject)
        .filter_by(id=ts.rd_project_id, tenant_id=ts.tenant_id)
        .with_for_update()
        .first()
    )
    if not rd or (ts.project_id and rd.linked_project_id != ts.project_id):
        raise ValueError("研发工时归属不一致")
    if (
        ts.work_date < rd.initiation_date
        or rd.close_date
        and ts.work_date > rd.close_date
    ):
        raise ValueError("超出研发项目核算期间")
    rows = (
        db.query(RdCost)
        .filter(
            RdCost.tenant_id == ts.tenant_id,
            RdCost.source_type.in_(["TIMESHEET", "CALCULATED"]),
            RdCost.status.notin_(["CANCELLED", "REPLACED"]),
            RdCost.source_id == ts.id,
        )
        .all()
    )
    if len(rows) > 1 or any(
        r.rd_project_id != rd.id
        or r.user_id != ts.user_id
        or r.source_type == "CALCULATED"
        for r in rows
    ):
        raise HTTPException(409, "研发原单有旧版或重复记录，请先核实，未重复写入")
    marker = _origin(db, ts, "R")
    amount, rate, fallback = estimate(db, ts)
    created = not rows
    if created:
        from uuid import uuid4

        cost = RdCost(
            tenant_id=ts.tenant_id,
            rd_project_id=rd.id,
            cost_no="TS-" + uuid4().hex,
            cost_type_id=rd_labor_type(db, ts.tenant_id).id,
            user_id=ts.user_id,
            source_type="TIMESHEET",
            source_id=ts.id,
            cost_date=ts.work_date,
        )
        db.add(cost)
    else:
        cost = rows[0]
    cost.cost_amount = amount
    cost.hours = ts.hours
    cost.hourly_rate = rate
    cost.status = "DRAFT" if fallback else "APPROVED"
    cost.cost_description = (
        "工时试算"
        + ("（默认费率待核）" if fallback else "")
        + " · "
        + (ts.work_content or "")
    )
    db.flush()
    if marker:
        marker.record_id = cost.id
    rd_total(db, rd.id)
    return dict(
        success=True,
        created=created,
        updated=not created,
        cost_id=cost.id,
        fallback=fallback,
    )
