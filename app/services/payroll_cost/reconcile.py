"""按公司/工号核对薪资、日考勤、工时来源及分摊明细。仅已审批工时可入账。"""

from collections import defaultdict, Counter
import json
import os

from sqlalchemy import func
from app.models.project import Project, ProjectCost, FinancialProjectCost
from app.models.tenant import Tenant
from app.models.rd_project import RdProject, RdCost, RdCostType
from app.models.timesheet import Timesheet
from app.models.user import User
from app.models.production.work_order import WorkOrder
from app.models.production.worker import Worker
from .links import for_rows, fields, timespan, validate_order
from app.models.payroll_cost import CostOrigin
from .rules import allocate, bounds, cents, dec, destination, LABELS, TYPES, OTHER, MAX


def company_for(db, tid):
    company = db.get(Tenant, tid)
    if not company or str(company.status).upper() != "ACTIVE":
        raise ValueError("当前公司不可用")
    return (company.settings or {}).get("payroll_company") or company.tenant_code


def staff_index(db, tid, company):
    """只按工号关联，历史离职员工保留，拒绝别名冲突与同号歧义。"""
    found = defaultdict(list)
    for uid, no in db.query(User.id, User.employee_no).filter(User.tenant_id == tid):
        if no and no.strip():
            found[no.strip()].append(uid)
    try:
        mapping = json.loads(os.environ.get("PAYROLL_EMPLOYEE_MAP", "{}")).get(
            str(tid), {}
        )
    except (ValueError, AttributeError) as exc:
        raise ValueError("员工映射配置无效") from exc
    if not isinstance(mapping, dict):
        raise ValueError("员工映射无效")
    for source, code in mapping.items():
        if (
            not isinstance(code, str)
            or not isinstance(source, str)
            or not source
            or len(found.get(code, [])) != 1
            or (source in found and found[source] != found[code])
        ):
            raise ValueError("工号映射缺失或有冲突")
        found[source] = found[code]
    return found


def reconcile(db, tid, batch):
    if batch.company != company_for(db, tid):
        raise ValueError("工资来源主体与当前公司不符")
    period = batch.period
    start, end = bounds(period)
    errors = []
    index = staff_index(db, tid, batch.company)
    user_map = {}
    roster = {p.employee_no for p in batch.payroll}
    for no in sorted(roster):
        ids = index.get(no, [])
        if len(ids) != 1:
            errors.append(f"工号 {no} 未绑定唯一的本公司员工")
        elif ids[0] in user_map:
            errors.append("不同薪资工号指向同一员工")
        else:
            user_map[ids[0]] = no
    clock = {}
    for a in batch.attendance:
        if a.employee_no not in roster:
            errors.append(f"考勤工号 {a.employee_no} 不在工资表")
        clock[a.employee_no, str(a.day), a.kind] = a
    rows = (
        db.query(Timesheet)
        .filter(
            Timesheet.tenant_id == tid,
            Timesheet.work_date.between(start, end),
            ~func.upper(func.coalesce(Timesheet.status, "")).in_(
                ["CANCELLED", "REJECTED"]
            ),
        )
        .order_by(Timesheet.work_date, Timesheet.user_id, Timesheet.id)
        .all()
    )
    missing_tenant = (
        db.query(Timesheet.id)
        .filter(
            Timesheet.tenant_id.is_(None),
            Timesheet.user_id.in_(list(user_map)),
            Timesheet.work_date.between(start, end),
        )
        .first()
    )
    if missing_tenant:
        errors.append("存在缺公司归属的工时，请核对原始数据")

    def fetch(m, ids):
        ids = sorted({v for v in ids if v})
        return {
            v.id: v
            for i in range(0, len(ids), 500)
            for v in db.query(m).filter(m.tenant_id == tid, m.id.in_(ids[i : i + 500]))
        }

    projects = fetch(Project, [r.project_id for r in rows])
    research = fetch(RdProject, [r.rd_project_id for r in rows])
    approvers = {uid for (uid,) in db.query(User.id).filter(User.tenant_id == tid)}
    links = for_rows(db, rows, tid)
    intervals = defaultdict(list)
    actual = Counter()
    days = Counter()
    memo = set()
    lines = []
    names = dict(OTHER)
    for row in rows:
        no = user_map.get(row.user_id)
        prefix = f"工时单 {row.id}"
        if not no:
            errors.append(f"{prefix} 未匹配本月薪资人员")
            continue
        if row.status != "APPROVED":
            errors.append(f"{prefix} 未完成审批")
            continue
        if row.approver_id == row.user_id:
            errors.append(f"{prefix} 存在自审")
        if row.approver_id not in approvers or not row.approve_time:
            errors.append(f"{prefix} 缺独立审批人或审批时间")
        if not (row.work_content or "").strip():
            errors.append(f"{prefix} 缺少具体任务依据")
        kind = row.overtime_type
        if kind not in TYPES or not row.hours or row.hours <= 0:
            errors.append(f"{prefix} 工时类型或时长无效")
            continue
        day = str(row.work_date)
        hours = cents(row.hours)
        key = (no, day, kind)
        actual[key] += hours
        days[no, day] += hours
        detail = fields(links.get(row.id))
        try:
            span = timespan(detail["start_at"], detail["end_at"], row.hours)
            if span:
                intervals[no, day].append((*span, row.id))
            if detail["machine_id"] or detail["work_order_id"]:
                mid = validate_order(
                    db,
                    tid,
                    row.user_id,
                    row.project_id,
                    detail["work_order_id"],
                    detail["machine_id"],
                )
                if row.rd_project_id or mid != detail["machine_id"]:
                    errors.append(f"{prefix} 生产工单或机台与报工去向不符")
        except ValueError as exc:
            errors.append(f"{prefix} {exc}")
        ref = (row.timesheet_no or "").strip()
        if ref:
            if ref in memo:
                errors.append(f"{prefix} 原始工时单号重复")
            memo.add(ref)
        dest = destination(row)
        if not dest:
            errors.append(f"{prefix} 未指定交付、研发或其他费用去向")
        elif row.rd_project_id:
            r = research.get(row.rd_project_id)
            if not r or (
                row.project_id
                and (
                    row.project_id != r.linked_project_id
                    or row.project_id not in projects
                )
            ):
                errors.append(f"{prefix} 研发项目与关联的交付项目不一致")
            elif (
                r.status not in ("APPROVED", "IN_PROGRESS", "COMPLETED")
                or r.approval_status != "APPROVED"
                or r.approved_by not in approvers
                or not r.approved_at
            ):
                errors.append(f"{prefix} 研发立项未批准或缺审批依据")
            elif r.initiation_date > row.work_date or (
                r.close_date and row.work_date > r.close_date
            ):
                errors.append(f"{prefix} 超出研发项目起止日期")
            else:
                names[dest] = r.project_no + " · " + r.project_name
        elif row.project_id:
            proj = projects.get(row.project_id)
            if not proj:
                errors.append(f"{prefix} 交付项目失效或不属于本公司")
            else:
                names[dest] = proj.project_code + " · " + proj.project_name
        if (kind == "LEAVE") != (dest == "LEAVE"):
            errors.append(f"{prefix} 带薪假期不能直接记入交付或研发")
        lines.append(
            dict(
                id=row.id,
                timesheet_no=ref,
                user_id=row.user_id,
                employee_no=no,
                date=day,
                kind=kind,
                hours=hours,
                destination=dest,
                task_id=row.task_id,
                task=row.task_name,
                evidence=row.work_content,
                approver=row.approver_id,
                approved=str(row.approve_time),
                attendance=clock[key].evidence if key in clock else None,
                linked_project=row.project_id if row.rd_project_id else None,
                **detail,
            )
        )
    for (no, day), spans in intervals.items():
        spans.sort()
        for a, b in zip(spans, spans[1:]):
            if a[1] > b[0]:
                errors.append(f"{no} {day} 工时单 {a[2]} 和 {b[2]} 的起止时间重叠")
    for (no, day), value in days.items():
        if value > 2400:
            errors.append(f"{no} {day} 同日工时超过24小时")
    for key in sorted(set(clock) | set(actual)):
        expected = cents(clock[key].hours) if key in clock else 0
        if actual[key] != expected:
            errors.append(
                f"{key[0]} {key[1]} {LABELS[key[2]]} 考勤 {dec(expected)} 小时，已批 {dec(actual[key])} 小时"
            )
    segments, problems = allocate(batch.payroll, lines, batch.direct)
    errors.extend(problems)
    totals = defaultdict(lambda: dict(hours=0, normal=0, employer=0, extra=0, amount=0))
    for line in lines:
        dest = line["destination"]
        if dest and dest.startswith("P:") and line["machine_id"]:
            dest += ":M:" + str(line["machine_id"])
            names[dest] = (
                names.get(line["destination"], line["destination"])
                + " · 机台 #"
                + str(line["machine_id"])
            )
            line["destination"] = dest
        if dest:
            a = totals[dest]
            for k in ("hours", "amount", "employer", "extra"):
                a[k] += line[k]
            a["normal"] += line["base"]
    for k, v in totals.items():
        v.update(code=k, name=names.get(k, k))
        if v["amount"] > MAX or k.startswith("R:") and v["amount"] > 999999999999:
            errors.append(f"{k} 金额超出精度")
    if sum(row["amount"] for row in totals.values()) != cents(batch.control_total):
        errors.append("工资控制数与全部去向合计不符")

    # 相关历史业务行不自动删除，非本模块产生的人工和未识别来源必须先处理。
    def scoped(m):
        return db.query(m).filter(m.tenant_id == tid, m.cost_date.between(start, end))

    conflicts = []
    by_id = {line["id"]: line for line in lines}
    marks = {
        o.origin: o.record_id
        for o in db.query(CostOrigin).filter(
            CostOrigin.tenant_id == tid, CostOrigin.origin.startswith("TIME:")
        )
    }
    replaced = []
    from sqlalchemy import or_, and_

    labor_names = [
        "LABOR",
        "人工",
        "人工费",
        "人工成本",
        "职工薪酬",
        "工资",
        "加班费",
        "直接人工",
        "人工费用",
        "薪酬",
        "加班工资",
    ]

    def is_labor(m):
        return or_(
            func.upper(func.trim(m.cost_type)).in_(labor_names),
            func.upper(func.trim(m.cost_category)).in_(labor_names),
        )

    if (
        db.query(ProjectCost.id)
        .filter(
            ProjectCost.tenant_id == tid,
            ProjectCost.cost_date.is_(None),
            is_labor(ProjectCost),
            func.upper(func.coalesce(ProjectCost.cost_basis, "ACTUAL")) == "ACTUAL",
        )
        .first()
    ):
        errors.append("有未标明发生日期的人工记录，请确认其期间")
    for row in scoped(ProjectCost).filter(
        is_labor(ProjectCost),
        (func.upper(func.coalesce(ProjectCost.cost_basis, "ACTUAL")) == "ACTUAL")
        | (
            (ProjectCost.cost_basis == "PLAN")
            & (ProjectCost.source_type == "LABOR_COST")
        ),
    ):
        if row.source_type in ("PAYROLL", "PAYROLL_REV"):
            continue
        if row.source_type == "WORK_ORDER" and any(
            l["work_order_id"] == row.source_id
            and l["destination"]
            and l["destination"].split(":M:")[0] == "P:" + str(row.project_id)
            for l in lines
        ):
            replaced.append(
                ("W", row.id, row.source_id, str(row.amount), row.cost_basis)
            )
            continue
        if row.source_type == "LABOR_COST" and (row.source_no or "").startswith("TS#"):
            key = row.source_no[3:]
            t = by_id.get(int(key)) if key.isascii() and key.isdigit() else None
            if (
                t
                and marks.get("TIME:" + key) == row.id
                and t["destination"]
                and t["destination"].split(":M:")[0] == "P:" + str(row.project_id)
                and t["user_id"] == row.source_id
                and t["date"] == str(row.cost_date)
            ):
                replaced.append(
                    ("P", row.id, row.source_no, str(row.amount), row.cost_basis)
                )
                continue
        # 工时审批桥接按 TCRB#工时单 入账，月结须替换，避免与核定工资重复。
        if row.source_type == "TCRB_LABOR" and (row.source_no or "").startswith("TCRB#"):
            key = row.source_no[5:]
            t = by_id.get(int(key)) if key.isascii() and key.isdigit() else None
            if (
                t
                and row.source_id == t["id"]
                and t["destination"]
                and t["destination"].split(":M:")[0] == "P:" + str(row.project_id)
                and t["date"] == str(row.cost_date)
            ):
                replaced.append(
                    ("T", row.id, row.source_no, str(row.amount), row.cost_basis)
                )
                continue
        conflicts.append("项目成本#" + str(row.id))
    for row in scoped(FinancialProjectCost).filter(is_labor(FinancialProjectCost)):
        if row.source_type != "VOID_IMPORT":
            conflicts.append("财务成本#" + str(row.id))
    for row in (
        scoped(RdCost)
        .join(RdCostType, RdCostType.id == RdCost.cost_type_id)
        .filter(
            RdCostType.category == "LABOR", RdCost.status.in_(("APPROVED", "DRAFT"))
        )
    ):
        if row.source_type in ("PAYROLL", "PAYROLL_REV"):
            continue
        if row.source_type == "TIMESHEET":
            t = by_id.get(row.source_id)
            mark = marks.get("TIME:" + str(row.source_id))
            if (
                t
                and (mark is None or mark == row.id)
                and t["destination"] == "R:" + str(row.rd_project_id)
                and t["user_id"] == row.user_id
                and t["date"] == str(row.cost_date)
            ):
                replaced.append(
                    ("R", row.id, row.source_id, str(row.cost_amount), row.status)
                )
                continue
        conflicts.append("研发成本#" + str(row.id))
    if conflicts:
        errors.append(
            "本月另有人工记录，请复核重叠并按原业务流程处理："
            + "、".join(conflicts[:12])
        )
    # 无工时对应的已完工人员工单也不能静默漏记。
    work = Counter()
    for line in lines:
        if line["work_order_id"]:
            work[line["work_order_id"]] += line["hours"]
    orders = []
    for order, uid in (
        db.query(WorkOrder, Worker.user_id)
        .outerjoin(
            Worker, and_(Worker.id == WorkOrder.assigned_to, Worker.tenant_id == tid)
        )
        .filter(
            WorkOrder.tenant_id == tid,
            WorkOrder.project_id.isnot(None),
            WorkOrder.status.in_(("DONE", "COMPLETED")),
            WorkOrder.task_type.notin_(("OUTSOURCE", "SUBCONTRACT")),
            or_(
                func.date(WorkOrder.actual_end_time).between(start, end),
                and_(
                    WorkOrder.actual_end_time.is_(None),
                    WorkOrder.plan_end_date.between(start, end),
                ),
            ),
        )
        .order_by(WorkOrder.id)
    ):
        day = (
            order.actual_end_time.date()
            if order.actual_end_time
            else order.plan_end_date
        )
        if not order.actual_hours or order.actual_hours <= 0:
            errors.append(f"工单 {order.id} 无实际工时，请核实，不以标准工时代替")
            continue
        from app.models.payroll_cost import LaborTimeLink

        past = (
            db.query(func.sum(Timesheet.hours))
            .join(LaborTimeLink, LaborTimeLink.timesheet_id == Timesheet.id)
            .filter(
                LaborTimeLink.tenant_id == tid,
                LaborTimeLink.work_order_id == order.id,
                Timesheet.status == "APPROVED",
                Timesheet.user_id == uid,
                Timesheet.tenant_id == tid,
                Timesheet.project_id == order.project_id,
                Timesheet.rd_project_id.is_(None),
                Timesheet.work_date < start,
            )
            .scalar()
            or 0
        )
        total = work[order.id] + cents(past)
        orders.append((order.id, uid, str(day), total, cents(order.actual_hours)))
        if not uid or total != cents(order.actual_hours):
            errors.append(
                f"生产工单 {order.id} 缺对应报工或实际时长不符，请按工单核对，禁止重复计人工"
            )
    return dict(
        source=batch.model_dump(mode="json"),
        people=segments,
        lines=lines,
        totals=sorted(totals.values(), key=lambda a: a["code"]),
        issues=errors,
        version="LABOR-2",
        orders=orders,
        replaced=sorted(replaced),
        mapping={str(k): v for k, v in user_map.items()},
    )
