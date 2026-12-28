"""按原单留存共享费用、在制测算、成本偏差与跟进依据。所有金额均按分对平。"""

from datetime import date
from decimal import Decimal
import json
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.organization import Employee
from app.models.project import ProjectCost, Machine
from app.models.payroll_cost import CostDocument
from app.models.production.material_tracking import MaterialConsumption
from app.models.production.work_order import WorkOrder
from app.services.payroll_cost.rules import digest, dec, cents, distribute, money
from app.services.payroll_cost.locking import ensure_open, has_table
from .controls import require_project, check_delivery
from .cost_basis import actual_project_cost_filter, sync_project_actual_cost


def prior(db, user, kind, reference):
    return (
        db.query(CostDocument)
        .filter_by(tenant_id=user.tenant_id, kind=kind, reference=reference)
        .first()
    )


def item(doc):
    return dict(
        id=doc.id,
        project_id=doc.project_id,
        actor=doc.actor_id,
        created_at=doc.created_at,
        kind=doc.kind,
        data=json.loads(doc.data),
    )


def persist(db, user, kind, pid, key, data):
    if not user.tenant_id or not has_table(db, CostDocument):
        raise HTTPException(503, "请安装成本单据增量表，并核对公司归属")
    value = json.loads(json.dumps(data, ensure_ascii=False, default=str))
    fp = digest([kind, pid, value])
    code = digest(key) if key else fp
    saved = prior(db, user, kind, code)
    if saved:
        if fp != saved.fingerprint:
            raise HTTPException(409, "原始单据编号已使用，内容不一致")
        return dict(**item(saved), replayed=True)
    doc = CostDocument(
        tenant_id=user.tenant_id,
        actor_id=user.id,
        project_id=pid,
        kind=kind,
        reference=code,
        fingerprint=fp,
        data=json.dumps(value, ensure_ascii=False, separators=(",", ":")),
    )
    db.add(doc)
    db.flush()
    return dict(**item(doc), replayed=False)


def save(db, user, fn, *args):
    try:
        result = fn(db, user, *args)
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "单据出现重复或并发操作，整笔已回滚") from exc
    except Exception:
        db.rollback()
        raise


def pool(db, user, form):
    if form.cost_type.upper() in {
        "LABOR",
        "工资",
        "人工",
        "人工费",
        "人工成本",
        "加班费",
    }:
        raise ValueError("薪酬与加班费须按人工原单核对")
    ensure_open(db, user.tenant_id, form.cost_date)
    return persist(
        db, user, "SHARED", None, form.source_no, form.model_dump(mode="json")
    )


def post_pool(db, user, pool_id, form):
    origin = (
        db.query(CostDocument)
        .filter_by(id=pool_id, tenant_id=user.tenant_id, kind="SHARED")
        .with_for_update()
        .first()
    )
    if not origin:
        raise HTTPException(404, "未找到本公司共享费用")
    data = json.loads(origin.data)
    day = date.fromisoformat(data["cost_date"])
    ensure_open(db, user.tenant_id, day)
    weights = {}
    for row in form.targets:
        pid = row.project_id
        check_delivery(db, require_project(db, user, pid))
        if (
            row.machine_id
            and not db.query(Machine.id)
            .filter_by(tenant_id=user.tenant_id, id=row.machine_id, project_id=pid)
            .first()
        ):
            raise ValueError("机台不属于受益项目")
        key = (pid, row.machine_id or 0)
        if key in weights:
            raise ValueError("存在重复受益对象")
        weights[key] = cents(row.weight)
    keys = sorted(weights)
    amounts = distribute(cents(data["amount"]), [weights[k] for k in keys])
    if min(amounts) <= 0:
        raise ValueError("受益对象金额不足一分，请核对权重")
    rows = [
        dict(
            project_id=k[0],
            machine_id=k[1] or None,
            weight=str(dec(weights[k])),
            amount=str(dec(n)),
        )
        for k, n in zip(keys, amounts)
    ]
    record = persist(
        db,
        user,
        "POOL_POST",
        None,
        pool_id,
        dict(
            source=pool_id, amount=data["amount"], targets=rows, evidence=form.evidence
        ),
    )
    if not record["replayed"]:
        from app.services.payroll_cost.locking import claim

        claim(db, user.tenant_id, "POOL:" + str(pool_id), digest(rows), user.id)
        for row in rows:
            db.add(
                ProjectCost(
                    tenant_id=user.tenant_id,
                    project_id=row["project_id"],
                    machine_id=row["machine_id"],
                    cost_type="EXPENSE",
                    cost_category=data["cost_category"],
                    cost_date=day,
                    cost_basis="ACTUAL",
                    source_type="SHARED_COST",
                    source_module="ALLOCATION",
                    source_id=pool_id,
                    source_no="POOL-" + str(pool_id),
                    amount=Decimal(row["amount"]),
                    tax_amount=0,
                    created_by=user.id,
                    description=data["cost_type"] + " · " + data["description"],
                )
            )
        for pid in sorted({k[0] for k in keys}):
            sync_project_actual_cost(db, pid)
    return record


def _budget(db, project, until):
    current = (
        db.query(ProjectBudget)
        .filter(
            ProjectBudget.project_id == project.id,
            ProjectBudget.tenant_id == project.tenant_id,
            ProjectBudget.status == "APPROVED",
            ProjectBudget.is_active.is_(True),
            (ProjectBudget.effective_date.is_(None))
            | (ProjectBudget.effective_date <= until),
            (ProjectBudget.expiry_date.is_(None))
            | (ProjectBudget.expiry_date >= until),
        )
        .order_by(ProjectBudget.approved_at.desc(), ProjectBudget.id.desc())
        .first()
    )
    limits = {}
    if current:
        for category, total in (
            db.query(
                ProjectBudgetItem.cost_category,
                func.sum(ProjectBudgetItem.budget_amount),
            )
            .filter(ProjectBudgetItem.budget_id == current.id)
            .group_by(ProjectBudgetItem.cost_category)
        ):
            limits[category] = total
    limits["总成本"] = current.total_amount if current else project.budget_amount
    return current.id if current else None, limits


def _actual(db, project, until):
    return db.query(ProjectCost).filter(
        ProjectCost.tenant_id == project.tenant_id,
        ProjectCost.project_id == project.id,
        actual_project_cost_filter(),
        ProjectCost.cost_date <= until,
    )


def variance(db, user, form):
    pid = form.project_id
    project = require_project(db, user, pid)
    begin = form.report_period.start_date
    until = form.report_period.end_date
    if begin > until:
        raise ValueError("结束日期不能早于开始日期")
    bid, limits = _budget(db, project, until)
    budget = limits["总成本"]
    q = _actual(db, project, until)
    actual = q.with_entities(func.sum(ProjectCost.amount)).scalar() or Decimal(0)
    period = q.filter(ProjectCost.cost_date >= begin)
    amounts = {
        key or "未分类": str(val)
        for key, val in period.with_entities(
            ProjectCost.cost_type, func.sum(ProjectCost.amount)
        ).group_by(ProjectCost.cost_type)
    }
    data = form.model_dump(mode="json")
    comparable = budget is not None and budget > 0
    variance = actual - budget if comparable else None
    data.update(
        budget_id=bid,
        budget=budget,
        actual_to_end=money(actual),
        variance=variance,
        exceeds=variance >= budget * form.variance_threshold if comparable else None,
        period_total=money(sum(Decimal(v) for v in amounts.values())),
        by_type=amounts,
        undated=db.query(ProjectCost.id)
        .filter_by(tenant_id=user.tenant_id, project_id=pid, cost_date=None)
        .filter(actual_project_cost_filter())
        .count(),
    )
    if form.include_details:
        if period.count() > 5000:
            raise ValueError("明细超过五千条，请缩小期间")
        data["details"] = [
            dict(id=r.id, date=r.cost_date, type=r.cost_type, amount=r.amount)
            for r in period.order_by(ProjectCost.id)
        ]
    return persist(db, user, "VARIANCE", pid, None, data)


def employee(db, user, uid):
    if (
        not db.query(Employee.id)
        .filter_by(id=uid, tenant_id=user.tenant_id, is_active=True)
        .first()
    ):
        raise ValueError("请选择本公司在职员工")


def alert_rule(db, user, form):
    project = require_project(db, user, form.project_id)
    for target in form.notification_recipients:
        employee(db, user, target)
    if len(
        {
            (line.cost_category, line.threshold_percentage)
            for line in form.alert_conditions
        }
    ) != len(form.alert_conditions):
        raise ValueError("预警条件不能重复")
    return persist(db, user, "RULE", project.id, None, form.model_dump(mode="json"))


def evaluate(db, user, pid):
    p = require_project(db, user, pid)
    today = date.today()
    _, limits = _budget(db, p, today)
    rows = (
        _actual(db, p, today)
        .with_entities(
            ProjectCost.cost_type,
            ProjectCost.cost_category,
            func.sum(ProjectCost.amount),
        )
        .group_by(ProjectCost.cost_type, ProjectCost.cost_category)
        .all()
    )
    actual = {"总成本": Decimal(0)}
    names = {"LABOR": "人工成本", "MATERIAL": "材料成本", "OUTSOURCING": "外包成本"}
    for kind, category, amount in rows:
        actual["总成本"] += amount
        for k in {kind, category, names.get(kind)} - {None, "总成本"}:
            actual[k] = actual.get(k, 0) + amount
    found = []
    seen = set()
    rules = (
        db.query(CostDocument)
        .filter_by(tenant_id=user.tenant_id, project_id=pid, kind="RULE")
        .order_by(CostDocument.id.desc())
    )
    for row in rules:
        config = json.loads(row.data)
        name = config["rule_name"]
        if name in seen:
            continue
        seen.add(name)
        if not config["enabled"]:
            continue
        for cond in config["alert_conditions"]:
            cat = cond["cost_category"]
            amount = actual.get(cat, Decimal(0))
            limit = limits.get(cat)
            rate = money(100 * amount / limit) if limit and limit > 0 else None
            found.append(
                dict(
                    rule=name,
                    category=cat,
                    used=str(money(amount)),
                    budget=str(limit) if limit else None,
                    percentage=str(rate) if rate is not None else None,
                    threshold=cond["threshold_percentage"],
                    alert_level=cond["alert_level"],
                    triggered=(
                        100 * amount >= limit * Decimal(cond["threshold_percentage"])
                    )
                    if rate is not None
                    else None,
                )
            )
    return found


def measure(db, user, form):
    require_project(db, user, form.project_id)
    employee(db, user, form.responsible_person)
    return persist(
        db,
        user,
        "MEASURE",
        form.project_id,
        [form.project_id, form.measure_name, form.implement_date],
        form.model_dump(mode="json"),
    )


def effect(db, user, form):
    require_project(db, user, form.project_id)
    employee(db, user, form.evaluated_by)
    q = db.query(CostDocument).filter_by(
        tenant_id=user.tenant_id, project_id=form.project_id, kind="MEASURE"
    )
    if form.measure_id:
        q = q.filter(CostDocument.id == form.measure_id)
    if q.count() != 1:
        raise ValueError("请明确指定本项目的一项控制措施")
    target = q.one()
    origin = json.loads(target.data)
    if (
        not date.fromisoformat(origin["implement_date"])
        <= form.evaluation_date
        <= date.today()
    ):
        raise ValueError("效果评价应在实际执行后填写，不能填写未来日期")
    rate = (form.actual_savings / Decimal(origin["expected_savings"])).quantize(
        Decimal(".0001")
    )
    if form.effectiveness_rate is not None and rate != form.effectiveness_rate:
        raise ValueError("所填达成率与实际节约额除以预计额不符")
    data = form.model_dump(mode="json")
    data.update(measure_id=target.id, effectiveness_rate=rate)
    return persist(
        db, user, "EFFECT", form.project_id, [target.id, form.evaluation_date], data
    )


def batch(db, user, form):
    """按工单列示完工和在制，物料用消耗单，转换成本取已确认的项目明细。只计算成本构成。"""
    from app.services.payroll_cost.locking import claim

    require_project(db, user, form.project_id)
    order = (
        db.query(WorkOrder)
        .filter_by(
            id=form.work_order_id, tenant_id=user.tenant_id, project_id=form.project_id
        )
        .with_for_update()
        .first()
    )
    if not order:
        raise HTTPException(404, "未找到本项目生产工单")
    full = order.plan_qty or 0
    done = order.completed_qty or 0
    if (
        full <= 0
        or not 0 <= done <= full
        or done != (order.qualified_qty or 0)
        or order.defect_qty
        or order.status in ("CANCELLED", "VOID", "REJECTED")
    ):
        raise ValueError("请核对实际投产、合格和在制数量，差异及报废须先单独处理")
    if form.started_qty > full or form.started_qty < done:
        raise ValueError("实际投产数量应介于工单已完工数与计划数之间")
    pending = form.started_qty - done
    if pending and form.completion_pct >= 100:
        raise ValueError("在制进度应低于 100%")
    materials = []
    for m in (
        db.query(MaterialConsumption)
        .filter_by(tenant_id=user.tenant_id, work_order_id=order.id)
        .order_by(MaterialConsumption.id)
    ):
        if (
            m.project_id != form.project_id
            or m.is_waste
            or m.consumption_type != "PRODUCTION"
            or not m.unit_price
            or m.unit_price <= 0
            or not m.consumption_qty
            or m.consumption_qty < 0
            or not m.total_cost
            or m.total_cost != money(m.unit_price * m.consumption_qty)
        ):
            raise ValueError("消耗记录的归属、金额或异常损耗尚未核实")
        materials.append(
            dict(
                id=m.id,
                amount=cents(m.total_cost),
                qty=str(m.consumption_qty),
                price=str(m.unit_price),
            )
        )
    if not materials:
        raise ValueError("本工单没有可核实的消耗记录，不能用采购金额代替")
    conversion = []
    keys = set(form.conversion_ids)
    if len(keys) != len(form.conversion_ids):
        raise ValueError("转换成本明细重复")
    if keys:
        costs = (
            db.query(ProjectCost)
            .filter(
                ProjectCost.id.in_(keys),
                ProjectCost.project_id == form.project_id,
                ProjectCost.tenant_id == user.tenant_id,
                actual_project_cost_filter(),
            )
            .order_by(ProjectCost.id)
            .with_for_update()
            .all()
        )
        if len(costs) != len(keys):
            raise ValueError("未找到全部有效转换成本原单")
        for line in costs:
            if (
                line.cost_type
                not in {
                    "EXPENSE",
                    "LABOR",
                    "OUTSOURCING",
                    "人工成本",
                    "制造费用",
                    "外包成本",
                }
                or line.amount <= 0
                or (
                    line.source_type
                    in ("PAYROLL", "PAYROLL_REV", "LABOR_COST", "ALLOCATION_OUT")
                )
                or (line.machine_id and line.machine_id != order.machine_id)
                or (line.source_type == "WORK_ORDER" and line.source_id != order.id)
            ):
                raise ValueError(
                    "转换成本须为工单独享的原单，月结人工按已关联工时自动取数"
                )
            from app.models.payroll_cost import CostOrigin

            if (
                db.query(CostOrigin.id)
                .filter_by(tenant_id=user.tenant_id, origin=f"SPLIT:{line.id}")
                .first()
            ):
                raise ValueError("请使用拆分后的受益明细")
            claim(
                db,
                user.tenant_id,
                "WIP:" + str(line.id),
                digest([order.id, line.amount, line.cost_date]),
                user.id,
            )
            conversion.append(dict(id=line.id, amount=cents(line.amount)))
    # 仅在授权服务内解封，输出工单汇总。不得向普通项目查看人返回工资原单。
    from app.models.payroll_cost import PayrollPeriod, PayrollRun, LaborTimeLink
    from app.models.timesheet import Timesheet
    from app.services.payroll_cost.book import unseal

    logs = (
        db.query(Timesheet)
        .join(LaborTimeLink, LaborTimeLink.timesheet_id == Timesheet.id)
        .filter(
            LaborTimeLink.tenant_id == user.tenant_id,
            LaborTimeLink.work_order_id == order.id,
            Timesheet.status == "APPROVED",
            Timesheet.tenant_id == user.tenant_id,
        )
        .all()
    )
    source_ids = {t.id for t in logs}
    runs = []
    labor = 0
    if source_ids:
        if any(t.project_id != form.project_id or t.rd_project_id for t in logs):
            raise ValueError("工单报工归属异常")
        months = {t.work_date.strftime("%Y-%m") for t in logs}
        periods = (
            db.query(PayrollPeriod)
            .filter(
                PayrollPeriod.tenant_id == user.tenant_id,
                PayrollPeriod.status == "CLOSED",
                PayrollPeriod.period.in_(months),
            )
            .all()
        )
        if len(periods) != len(months):
            raise ValueError("有未完成薪酬核对的报工，暂不能确认转换成本")
        for period in sorted(periods, key=lambda p: p.period):
            job = (
                db.query(PayrollRun)
                .filter_by(
                    id=period.current_id,
                    period_id=period.id,
                    tenant_id=user.tenant_id,
                    status="CLOSED",
                )
                .one()
            )
            for row in unseal(job)["lines"]:
                if row["id"] in source_ids and row["work_order_id"] == order.id:
                    labor += row["amount"]
                    source_ids.remove(row["id"])
            runs.append(job.id)
        if source_ids:
            raise ValueError("工单报工与月结版本不能逐笔对应")
    m = sum(row["amount"] for row in materials)
    c = sum(row["amount"] for row in conversion) + labor
    if not c:
        raise ValueError("没有核定转换成本，请核对工单报工、外协或制造费用")

    def split(n, pct):
        return distribute(n, [done * 10000, pending * cents(pct)])

    m1, m2 = split(m, form.material_pct)
    c1, c2 = split(c, form.completion_pct)
    result = form.model_dump(mode="json")
    result.update(
        order_no=order.work_order_no,
        finished_qty=done,
        in_progress_qty=pending,
        material_rows=materials,
        conversion_rows=conversion,
        labor_runs=runs,
        labor=dec(labor),
        material=dec(m),
        conversion=dec(c),
        total=dec(m + c),
        finished=dec(m1 + c1),
        in_progress=dec(m2 + c2),
        finished_material=dec(m1),
        finished_conversion=dec(c1),
        pending_material=dec(m2),
        pending_conversion=dec(c2),
    )
    return persist(db, user, "BATCH", form.project_id, None, result)
