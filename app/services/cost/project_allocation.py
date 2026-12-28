"""费用从原单转入受益项目或机台，按分对平，原金额只参与一次统计。"""

from decimal import Decimal
from sqlalchemy import func
from fastapi import HTTPException
from app.models.project import ProjectCost, Machine
from app.models.budget import ProjectCostAllocationRule
from app.models.timesheet import Timesheet
from app.models.payroll_cost import CostOrigin
from app.services.payroll_cost.rules import cents, dec, digest, distribute, bounds
from app.services.payroll_cost.locking import claim, ensure_open, has_table
from .cost_basis import sync_project_actual_cost
from .controls import require_project, check_delivery


def by_rule(db, actor, row, rid):
    rule = (
        db.query(ProjectCostAllocationRule)
        .filter_by(id=rid, tenant_id=actor.tenant_id, is_active=True)
        .first()
    )
    if (
        not rule
        or not rule.project_ids
        or (rule.effective_date and rule.effective_date > row.cost_date)
        or (rule.expiry_date and rule.expiry_date < row.cost_date)
    ):
        raise ValueError("分摊规则已失效或没有明确目标项目")
    if (rule.cost_type and row.cost_type != rule.cost_type) or (
        rule.cost_category and row.cost_category != rule.cost_category
    ):
        raise ValueError("费用分类不符合规则")
    dest = []
    for pid in rule.project_ids:
        p = require_project(db, actor, pid)
        if rule.allocation_basis == "MACHINE_COUNT":
            qty = db.query(Machine).filter_by(project_id=pid).count()
        elif rule.allocation_basis == "HOURS":
            begin, end = bounds(row.cost_date.strftime("%Y-%m"))
            qty = (
                db.query(func.sum(Timesheet.hours))
                .filter(
                    Timesheet.tenant_id == actor.tenant_id,
                    Timesheet.project_id == pid,
                    Timesheet.rd_project_id.is_(None),
                    Timesheet.status == "APPROVED",
                    Timesheet.work_date.between(begin, end),
                    Timesheet.overtime_type.notin_(["LEAVE"]),
                )
                .scalar()
            )
        elif rule.allocation_basis == "REVENUE":
            raise ValueError("合同额不代表已确认收入，请提供财务核实后的受益权重")
        else:
            raise ValueError("该规则须手工确认金额或权重")
        dest.append(dict(project_id=p.id, weight=qty))
    return dest


def split(db, actor, pid, cid, request):
    if not actor.tenant_id or not has_table(db, CostOrigin):
        raise HTTPException(503, "请安装成本来源增量表")
    source = require_project(db, actor, pid)
    row = (
        db.query(ProjectCost)
        .filter_by(id=cid, tenant_id=actor.tenant_id, project_id=pid)
        .with_for_update()
        .first()
    )
    if not row:
        raise HTTPException(404, "未找到原始成本")
    if request.cost_id != cid or bool(request.rule_id) == bool(
        request.allocation_targets
    ):
        raise ValueError("请核对原单，并在规则和手工分配之间选择一种")
    if (
        not row.cost_date
        or not row.amount
        or row.amount <= 0
        or row.source_type not in ("MANUAL", None, "")
    ):
        raise ValueError("仅可分配正数的独立手工费用，系统原单请按来源办理")
    if (row.cost_basis or "ACTUAL") != "ACTUAL":
        raise ValueError("只能分摊实际费用")
    if (row.cost_type or "").upper() in ("LABOR", "人工", "人工费", "人工成本", "工资"):
        raise ValueError("人员工资由人工月结负责，不可重复分配")
    if (
        db.query(CostOrigin.id)
        .filter_by(tenant_id=actor.tenant_id, origin="WIP:" + str(row.id))
        .first()
    ):
        raise ValueError("原单已经用于工单转换成本，不能再次分配")
    check_delivery(db, source)
    ensure_open(db, actor.tenant_id, row.cost_date)
    targets = (
        by_rule(db, actor, row, request.rule_id)
        if request.rule_id
        else request.allocation_targets
    )
    if not targets or len(targets) > 500:
        raise ValueError("请选择 1 至 500 个受益对象")
    measure = "weight" if "weight" in targets[0] else "amount"
    dest = {}
    for target in targets:
        if not isinstance(target, dict) or set(target) - {
            "project_id",
            "machine_id",
            measure,
        }:
            raise ValueError("分配行只允许项目、机台和相同计价方式")
        mid = target.get("machine_id")
        target_id = target.get("project_id")
        if mid is not None:
            if type(mid) is not int or mid <= 0:
                raise ValueError("机台编号无效")
            machine = db.query(Machine).filter_by(id=mid).first()
            if not machine or target_id is not None and target_id != machine.project_id:
                raise ValueError("机台与目标项目不符")
            target_id = machine.project_id
        if type(target_id) is not int or target_id <= 0:
            raise ValueError("请选择目标项目或机台")
        p = require_project(db, actor, target_id)
        check_delivery(db, p)
        key = (p.id, mid or 0)
        if key in dest:
            raise ValueError("不能重复指定同一受益对象")
        if target.get(measure) is None:
            raise ValueError("分摊金额或权重缺失")
        value = cents(target[measure])
        if value <= 0:
            raise ValueError("分配金额或权重必须大于零")
        dest[key] = value
    keys = sorted(dest)
    weights = [dest[k] for k in keys]
    if measure == "amount" and sum(weights) != cents(row.amount):
        raise ValueError("分配金额合计须等于原费用")
    values = distribute(cents(row.amount), weights)
    taxes = distribute(cents(row.tax_amount or 0), weights)
    if min(values) <= 0:
        raise ValueError("分配后有零金额，请调整分配对象")
    fp = digest([pid, cid, request.rule_id, measure, keys, weights, values, taxes])
    _, new = claim(db, actor.tenant_id, "SPLIT:" + str(row.id), fp, actor.id)
    if not new:
        last = (
            db.query(ProjectCost)
            .filter_by(
                tenant_id=actor.tenant_id, source_id=row.id, source_type="ALLOCATED"
            )
            .order_by(ProjectCost.id)
            .all()
        )
        if len(last) != len(keys) or any(
            (a.project_id, a.machine_id or 0) != key or a.amount != dec(amount)
            for a, key, amount in zip(last, keys, values)
        ):
            raise HTTPException(409, "之前的分配明细不一致，请复核原单")
        return last, True

    def line(target, machine, amount, tax, kind):
        item = ProjectCost(
            tenant_id=actor.tenant_id,
            project_id=target,
            machine_id=machine,
            cost_type=row.cost_type,
            cost_category=row.cost_category,
            cost_basis="ACTUAL",
            cost_date=row.cost_date,
            created_by=actor.id,
            amount=amount,
            tax_amount=tax,
            source_module="ALLOCATION",
            source_type=kind,
            source_id=row.id,
            source_no="SPLIT-" + str(row.id),
            description=f"原单 #{row.id} 分摊 · "
            + (
                f"规则 {request.rule_id}"
                if request.rule_id
                else ("手工核定" if measure == "amount" else "受益权重")
            ),
        )
        db.add(item)
        return item

    line(
        row.project_id,
        row.machine_id,
        -row.amount,
        -(row.tax_amount or Decimal(0)),
        "ALLOCATION_OUT",
    )
    parts = [
        line(dest_id, mid or None, dec(val), dec(tax), "ALLOCATED")
        for (dest_id, mid), val, tax in zip(keys, values, taxes)
    ]
    db.flush()
    for p in sorted({pid} | {k[0] for k in keys}):
        sync_project_actual_cost(db, p)
    return parts, False
