"""锁定来源月份后以项目/研发汇总入账；冲销只追加负数，保留原版本。"""

from datetime import datetime
from sqlalchemy import func
from app.models.project import Project, ProjectCost
from app.models.payroll_cost import CostPosting
from app.models.rd_project import RdCost, RdCostType, RdProject
from app.services.cost.cost_basis import sync_project_actual_cost
from .rules import dec, bounds


def rd_labor_type(db, tenant_id):
    # 不携带任何税前加计扣除推定。
    row = (
        db.query(RdCostType)
        .filter(
            RdCostType.category == "LABOR",
            RdCostType.is_active.is_(True),
            (RdCostType.tenant_id == tenant_id) | RdCostType.tenant_id.is_(None),
        )
        .order_by(RdCostType.tenant_id.is_(None), RdCostType.id)
        .first()
    )
    if row is None:
        row = RdCostType(
            type_code=f"LABOR-{tenant_id}",
            type_name="项目研发人工",
            category="LABOR",
            tenant_id=tenant_id,
            is_deductible=False,
            deduction_rate=0,
            is_active=True,
        )
        db.add(row)
        db.flush()
    return row


def rd_total(db, project_id):
    db.flush()
    project = db.get(RdProject, project_id)
    project.total_cost = (
        db.query(func.coalesce(func.sum(RdCost.cost_amount), 0))
        .filter(RdCost.rd_project_id == project_id, RdCost.status == "APPROVED")
        .scalar()
    )


def _replaced_groups(snapshot):
    """按类型分组快照中的被替换行，并保留冲销时要恢复的原状态。"""
    groups = {k: {} for k in ("P", "R", "W", "T")}
    for item in snapshot.get("replaced") or []:
        kind, row_id, *_rest = item
        prior = item[4] if len(item) > 4 else None
        if kind in groups:
            groups[kind][row_id] = prior
    return groups


def _restore_replaced(db, tid, start, end, snapshot, touched, research):
    """冲销时把月结阶段置为 REPLACED 的暂估行恢复为原状态。"""
    groups = _replaced_groups(snapshot)
    for cost in db.query(ProjectCost).filter(
        ProjectCost.tenant_id == tid,
        ProjectCost.id.in_(groups["P"] or {-1}),
        ProjectCost.cost_date.between(start, end),
        ProjectCost.source_type == "LABOR_COST",
        ProjectCost.source_no.startswith("TS#"),
        ProjectCost.cost_basis == "REPLACED",
    ):
        prior = groups["P"].get(cost.id) or "ACTUAL"
        cost.cost_basis = prior if prior in ("ACTUAL", "PLAN") else "ACTUAL"
        touched.add(cost.project_id)
    for cost in db.query(ProjectCost).filter(
        ProjectCost.tenant_id == tid,
        ProjectCost.id.in_(groups["W"] or {-1}),
        ProjectCost.source_type == "WORK_ORDER",
        ProjectCost.cost_date.between(start, end),
        ProjectCost.cost_basis == "REPLACED",
    ):
        prior = groups["W"].get(cost.id) or "ACTUAL"
        cost.cost_basis = prior if prior else "ACTUAL"
        touched.add(cost.project_id)
    for cost in db.query(ProjectCost).filter(
        ProjectCost.tenant_id == tid,
        ProjectCost.id.in_(groups["T"] or {-1}),
        ProjectCost.source_type == "TCRB_LABOR",
        ProjectCost.cost_date.between(start, end),
        ProjectCost.cost_basis == "REPLACED",
    ):
        prior = groups["T"].get(cost.id) or "ACTUAL"
        cost.cost_basis = prior if prior in ("ACTUAL", "PLAN") else "ACTUAL"
        touched.add(cost.project_id)
    for row in db.query(RdCost).filter(
        RdCost.tenant_id == tid,
        RdCost.id.in_(groups["R"] or {-1}),
        RdCost.cost_date.between(start, end),
        RdCost.source_type == "TIMESHEET",
        RdCost.status == "REPLACED",
    ):
        prior = groups["R"].get(row.id) or "APPROVED"
        row.status = prior if prior in ("APPROVED", "DRAFT") else "APPROVED"
        research.add(row.rd_project_id)


def post(db, period, run, snapshot, actor, reverse=False):
    start, end = bounds(period.period)
    tid = period.tenant_id
    touched = set()
    research = set()
    db.info["posting_labor"] = True
    try:
        if reverse:
            # 幂等：已存在冲销分录时不允许重复冲销，避免金额翻倍。
            if (
                db.query(CostPosting.id)
                .filter_by(tenant_id=tid, run_id=run.id, kind="REVERSE")
                .first()
            ):
                raise ValueError("该版本已冲销，请勿重复操作")
            _restore_replaced(db, tid, start, end, snapshot, touched, research)
        else:
            # 只替换本模块可逐笔回溯的暂估行，保留参考原值，绝不清空历史期间。
            groups = _replaced_groups(snapshot)
            for cost in db.query(ProjectCost).filter(
                ProjectCost.tenant_id == tid,
                ProjectCost.id.in_(groups["P"] or {-1}),
                ProjectCost.cost_date.between(start, end),
                ProjectCost.source_type == "LABOR_COST",
                ProjectCost.source_no.startswith("TS#"),
                ProjectCost.cost_basis.in_(["ACTUAL", "PLAN"]),
            ):
                cost.cost_basis = "REPLACED"
                touched.add(cost.project_id)
            for cost in db.query(ProjectCost).filter(
                ProjectCost.tenant_id == tid,
                ProjectCost.id.in_(groups["W"] or {-1}),
                ProjectCost.source_type == "WORK_ORDER",
                ProjectCost.cost_date.between(start, end),
            ):
                cost.cost_basis = "REPLACED"
                touched.add(cost.project_id)
            for cost in db.query(ProjectCost).filter(
                ProjectCost.tenant_id == tid,
                ProjectCost.id.in_(groups["T"] or {-1}),
                ProjectCost.source_type == "TCRB_LABOR",
                ProjectCost.cost_date.between(start, end),
                ProjectCost.cost_basis.in_(["ACTUAL", "PLAN"]),
            ):
                cost.cost_basis = "REPLACED"
                touched.add(cost.project_id)
            for row in db.query(RdCost).filter(
                RdCost.tenant_id == tid,
                RdCost.id.in_(groups["R"] or {-1}),
                RdCost.cost_date.between(start, end),
                RdCost.source_type == "TIMESHEET",
                RdCost.status.in_(["APPROVED", "DRAFT"]),
            ):
                row.status = "REPLACED"
                research.add(row.rd_project_id)
        initial = {
            item.destination: item
            for item in db.query(CostPosting).filter_by(
                tenant_id=tid, run_id=run.id, kind="CLOSE"
            )
        }
        sign = -1 if reverse else 1
        kind = "REVERSE" if reverse else "CLOSE"
        source = "PAYROLL_REV" if reverse else "PAYROLL"
        for line in snapshot["totals"]:
            dest = line["code"]
            amount = dec(line["amount"])
            if reverse and (dest not in initial or initial[dest].amount != amount):
                raise ValueError("原始月结分录不匹配")
            entry = CostPosting(
                tenant_id=tid,
                run_id=run.id,
                kind=kind,
                destination=dest,
                amount=sign * amount,
                original_id=initial[dest].id if reverse else None,
            )
            db.add(entry)
            db.flush()
            code = f"LC-{tid}-{entry.id}"
            label = (
                f"{period.period} 人工{'冲销' if reverse else '月结'} V{run.version}"
            )
            if dest.startswith("P:"):
                from app.models.project import Machine

                obj = dest.split(":")
                pid = int(obj[1])
                mid = int(obj[3]) if len(obj) == 4 else None
                if (
                    mid
                    and not db.query(Machine.id)
                    .filter_by(id=mid, tenant_id=tid, project_id=pid)
                    .first()
                ):
                    raise ValueError("机台归属已变更")
                if not db.query(Project.id).filter_by(tenant_id=tid, id=pid).first():
                    raise ValueError("项目归属已变更")
                cost = ProjectCost(
                    tenant_id=tid,
                    project_id=pid,
                    machine_id=mid,
                    cost_type="LABOR",
                    cost_category="核定人工",
                    description=label,
                    cost_date=end,
                    source_module="PAYROLL",
                    source_type=source,
                    source_id=entry.id,
                    source_no=code,
                    amount=entry.amount,
                    tax_amount=0,
                    cost_basis="ACTUAL",
                    created_by=actor.id,
                )
                db.add(cost)
                db.flush()
                entry.project_cost_id = cost.id
                touched.add(pid)
            elif dest.startswith("R:"):
                rid = int(dest[2:])
                if not db.query(RdProject.id).filter_by(tenant_id=tid, id=rid).first():
                    raise ValueError("研发归属已变更")
                row = RdCost(
                    tenant_id=tid,
                    rd_project_id=rid,
                    cost_type_id=rd_labor_type(db, tid).id,
                    cost_no=code,
                    cost_date=end,
                    cost_amount=entry.amount,
                    cost_description=label,
                    hours=sign * dec(line["hours"]),
                    source_type=source,
                    source_id=entry.id,
                    status="APPROVED",
                    approved_by=actor.id,
                    approved_at=datetime.now(),
                    deductible_amount=None,
                )
                db.add(row)
                db.flush()
                entry.rd_cost_id = row.id
                research.add(rid)
        for pid in sorted(touched):
            sync_project_actual_cost(db, pid)
        for rid in sorted(research):
            rd_total(db, rid)
        db.flush()
        if reverse and set(initial) != {row["code"] for row in snapshot["totals"]}:
            raise ValueError("冲销未覆盖全部原始记录")
        total = (
            db.query(func.coalesce(func.sum(CostPosting.amount), 0))
            .filter_by(run_id=run.id, tenant_id=tid)
            .scalar()
        )
        if total != (0 if reverse else sum(dec(v["pay"]) for v in snapshot["people"])):
            raise ValueError("已入账合计与薪资总额不一致，已取消本次操作")
    finally:
        db.info.pop("posting_labor", None)
