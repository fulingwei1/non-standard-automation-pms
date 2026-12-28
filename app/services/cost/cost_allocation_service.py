# -*- coding: utf-8 -*-
"""
费用分摊服务
"""

from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.rd_project import RdCost, RdCostAllocationRule, RdProject


def query_allocatable_costs(
    db: Session, rule: RdCostAllocationRule, cost_ids: Optional[List[int]]
) -> List[RdCost]:
    """
    查询需要分摊的费用

    Returns:
        List[RdCost]: 费用列表
    """
    from app.models.rd_project import RdCostType
    from sqlalchemy import func

    query = (
        db.query(RdCost)
        .join(RdCostType, RdCostType.id == RdCost.cost_type_id)
        .filter(
            RdCost.tenant_id == rule.tenant_id,
            RdCost.status == "APPROVED",
            RdCost.is_allocated.is_(False),
            (RdCostType.tenant_id == rule.tenant_id) | RdCostType.tenant_id.is_(None),
            RdCostType.category != "LABOR",
            func.upper(func.coalesce(RdCost.source_type, "MANUAL")) == "MANUAL",
            RdCost.user_id.is_(None),
            RdCost.hourly_rate.is_(None),
            RdCost.hours.is_(None),
        )
    )
    if rule.cost_type_ids:
        query = query.filter(RdCost.cost_type_id.in_(rule.cost_type_ids))

    if cost_ids:
        query = query.filter(RdCost.id.in_(cost_ids))
    return query.order_by(RdCost.id).with_for_update().all()


def create_allocated_cost(
    db: Session,
    cost: RdCost,
    project_id: int,
    rate: float,
    rule_id: int,
    generate_cost_no,
    *,
    amount=None,
    deduction=None,
) -> RdCost:
    """
    创建分摊后的费用记录

    Returns:
        RdCost: 分摊后的费用记录
    """
    allocated_amount = (
        amount if amount is not None else cost.cost_amount * Decimal(str(rate)) / 100
    )

    allocated_cost = RdCost(
        tenant_id=cost.tenant_id,
        cost_no=generate_cost_no(db),
        rd_project_id=project_id,
        cost_type_id=cost.cost_type_id,
        cost_date=cost.cost_date,
        cost_amount=allocated_amount,
        cost_description=f"{cost.cost_description or ''}（分摊自费用{cost.cost_no}）",
        source_type="ALLOCATED",
        source_id=cost.id,
        is_allocated=True,
        allocation_rule_id=rule_id,
        allocation_rate=Decimal(str(rate)),
        deductible_amount=deduction
        if amount is not None
        else (
            allocated_amount * (cost.deductible_amount / cost.cost_amount)
            if cost.deductible_amount and cost.cost_amount > 0
            else None
        ),
        status="APPROVED",
        remark=f"由规则{rule_id}自动分摊",
    )

    db.add(allocated_cost)
    db.flush()

    # 更新目标项目的总费用
    project = db.query(RdProject).filter(RdProject.id == project_id).first()
    if project:
        project.total_cost = (project.total_cost or 0) + allocated_amount

    return allocated_cost


def allocate_shared_rd(db, user, rule_id, ids, generate):
    """研发共享费用按受益月份分配。原单退至留档状态，人工只能从薪酬原单归集。"""
    from sqlalchemy import func
    from app.models.timesheet import Timesheet
    from app.services.payroll_cost.rules import cents, dec, bounds, digest, distribute
    from app.services.payroll_cost.locking import claim, ensure_open
    from app.services.payroll_cost.posting import rd_total

    tid = user.tenant_id
    rule = (
        db.query(RdCostAllocationRule)
        .filter_by(tenant_id=tid, id=rule_id, is_active=True)
        .first()
    )
    if not rule or rule.allocation_basis not in ("HOURS", "HEADCOUNT"):
        raise ValueError("请核对启用中的本公司工时或人数规则，收入依据不可自动平均分配")
    if not ids or len(ids) > 500 or len(ids) != len(set(ids)):
        raise ValueError("须明确选择不重复的共享费用单，单次最多 500 条")
    src = query_allocatable_costs(db, rule, ids)
    if len(src) != len(ids):
        raise ValueError("仅能分配本公司未处理的已批准非人工共享费用")
    q = db.query(RdProject).filter(
        RdProject.tenant_id == tid,
        RdProject.approval_status == "APPROVED",
        RdProject.status.in_(("APPROVED", "IN_PROGRESS", "COMPLETED")),
    )
    if rule.project_ids:
        q = q.filter(RdProject.id.in_(rule.project_ids))
    projects = q.order_by(RdProject.id).all()
    if not projects or (
        rule.project_ids and len(projects) != len(set(rule.project_ids))
    ):
        raise ValueError("受益研发项目不完整或尚未获批")
    touched = set()
    details = []
    for item in src:
        day = item.cost_date
        ensure_open(db, tid, day)
        if (
            item.cost_amount <= 0
            or (rule.effective_date and day < rule.effective_date)
            or (rule.expiry_date and day > rule.expiry_date)
        ):
            raise ValueError("原始金额应为正数且费用发生日在规则有效期内")
        begin, end = bounds(day.strftime("%Y-%m"))
        enabled = [
            p.id
            for p in projects
            if p.initiation_date <= day and (not p.close_date or p.close_date >= day)
        ]
        weight = (
            func.sum(Timesheet.hours)
            if rule.allocation_basis == "HOURS"
            else func.count(func.distinct(Timesheet.user_id))
        )
        rows = (
            db.query(Timesheet.rd_project_id, weight)
            .filter(
                Timesheet.tenant_id == tid,
                Timesheet.rd_project_id.in_(enabled),
                Timesheet.work_date.between(begin, end),
                Timesheet.status == "APPROVED",
                Timesheet.approver_id != Timesheet.user_id,
                Timesheet.approve_time.isnot(None),
                Timesheet.overtime_type.in_(
                    ("NORMAL", "OVERTIME", "WEEKEND", "HOLIDAY", "COMP_TIME")
                ),
                Timesheet.hours > 0,
            )
            .group_by(Timesheet.rd_project_id)
            .order_by(Timesheet.rd_project_id)
            .all()
        )
        if not rows:
            raise ValueError("当月无合格受益工时或人数，不能平均分摊")
        weights = [cents(v) for _, v in rows]
        amounts = distribute(cents(item.cost_amount), weights)
        if item.deductible_amount is not None and not (
            0 <= item.deductible_amount <= item.cost_amount
        ):
            raise ValueError("可扣除额超出原单范围")
        deductions = distribute(cents(item.deductible_amount or 0), amounts)
        rates = distribute(10000, weights)
        _, fresh = claim(
            db,
            tid,
            "RD_ALLOC:" + str(item.id),
            digest([rule.id, weights, amounts]),
            user.id,
        )
        if not fresh:
            raise ValueError("原单已分配")
        for (pid, _), n, d, rate in zip(rows, amounts, deductions, rates):
            if not n:
                continue
            part = create_allocated_cost(
                db,
                item,
                pid,
                dec(rate),
                rule.id,
                generate,
                amount=dec(n),
                deduction=dec(d) if item.deductible_amount is not None else None,
            )
            touched.add(pid)
            details.append(
                dict(
                    source=item.id,
                    target=pid,
                    id=part.id,
                    amount=str(dec(n)),
                    weight=str(_),
                )
            )
        item.status = "REPLACED"
        item.is_allocated = True
        item.allocation_rule_id = rule.id
        touched.add(item.rd_project_id)
    for pid in sorted(touched):
        rd_total(db, pid)
    return dict(
        allocated_count=len(src),
        target_projects=len({d["target"] for d in details}),
        details=details,
    )
