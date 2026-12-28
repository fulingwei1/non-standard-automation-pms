"""报价预算与项目实际对比。总数、明细、月度共用同一口径。"""

from collections import defaultdict
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.api import deps
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.services.cost.controls import visible
from app.services.cost.cost_basis import actual_project_cost_filter
from app.api.v1.endpoints.cost_ledger import authorize
from app.services.cost.project_margin import (
    contract_bases,
    unreconciled,
    cost_check,
    rounded,
    margin,
)

router = APIRouter(dependencies=[Depends(deps.require_module("cost-finance"))])


def _rows(db, user, project_id=None):
    authorize(db, user)
    query = visible(db, user)
    if project_id:
        query = query.filter(Project.id == project_id)
    else:
        query = query.filter(Project.is_active.is_(True))
    projects = query.order_by(Project.id).all()
    contracts = contract_bases(db, projects)
    pending = unreconciled(db, projects)
    costs = defaultdict(dict)
    for pid, kind, value in (
        db.query(
            ProjectCost.project_id, ProjectCost.cost_type, func.sum(ProjectCost.amount)
        )
        .filter(
            ProjectCost.tenant_id == user.tenant_id,
            ProjectCost.project_id.in_(query.with_entities(Project.id)),
            actual_project_cost_filter(),
        )
        .group_by(ProjectCost.project_id, ProjectCost.cost_type)
    ):
        name = kind or "OTHER"
        costs[pid][name] = costs[pid].get(name, Decimal(0)) + value
    for p in projects:
        basis = contracts[p.id]
        if (
            project_id is None
            and not basis.gross
            and not p.budget_amount
            and not costs[p.id]
        ):
            continue
        budget = p.budget_amount or Decimal(0)
        parts = costs[p.id]
        actual = sum(parts.values(), Decimal(0))
        problem = cost_check(p, actual, pending)
        planned = margin(basis.net, budget)
        earned = None if problem else margin(basis.net, actual)
        valid = not problem
        yield dict(
            project_id=p.id,
            project_code=p.project_code,
            project_name=p.project_name,
            product_category=p.product_category,
            stage=p.stage,
            contract_amount=basis.gross,
            amount_without_tax=basis.net,
            margin_note=basis.reason or problem,
            cost_note=problem,
            budget_amount=budget,
            actual_cost=actual,
            cost_available=valid,
            planned_margin=planned,
            actual_margin=earned,
            margin_gap=earned - planned
            if earned is not None and planned is not None
            else None,
            budget_variance_pct=float(rounded((actual - budget) / budget * 100))
            if budget > 0 and valid
            else None,
            overrun=actual > budget if budget > 0 and valid else None,
            cost_breakdown={k: float(v) for k, v in parts.items()},
        )


@router.get("/list")
def compare_list(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    rows = list(_rows(db, current_user))

    def total(k):
        return sum((v[k] for v in rows if v[k] is not None), Decimal(0))

    def combined(field, valid):
        ready = [v for v in rows if v[valid] is not None]
        return margin(
            sum(v["amount_without_tax"] for v in ready), sum(v[field] for v in ready)
        )

    return dict(
        projects=rows,
        summary=dict(
            total_projects=len(rows),
            pending_count=sum(bool(v["margin_note"]) for v in rows),
            planned_count=sum(v["planned_margin"] is not None for v in rows),
            actual_count=sum(v["actual_margin"] is not None for v in rows),
            total_contract=total("contract_amount"),
            total_actual=total("actual_cost"),
            total_budget=total("budget_amount"),
            overrun_count=sum(v["overrun"] is True for v in rows),
            overall_planned_margin=combined("budget_amount", "planned_margin"),
            overall_actual_margin=combined("actual_cost", "actual_margin"),
        ),
    )


@router.get("/{project_id}")
def compare_detail(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    data = next(_rows(db, current_user, project_id), None)
    if project_id <= 0 or not data:
        raise HTTPException(404, "未找到可查看项目")
    months = {}
    counts = defaultdict(int)
    for cost in db.query(ProjectCost).filter(
        ProjectCost.tenant_id == current_user.tenant_id,
        ProjectCost.project_id == project_id,
        actual_project_cost_filter(),
    ):
        month = cost.cost_date.strftime("%Y-%m") if cost.cost_date else "未标期间"
        kind = cost.cost_type or "OTHER"
        counts[kind] += 1
        row = months.setdefault(month, {"month": month, "total": Decimal(0)})
        row[kind] = row.get(kind, Decimal(0)) + cost.amount
        row["total"] += cost.amount
    return dict(
        project=dict(
            id=project_id,
            name=data["project_name"],
            code=data["project_code"],
            **{
                k: data[k]
                for k in (
                    "contract_amount",
                    "amount_without_tax",
                    "cost_note",
                    "margin_note",
                    "actual_cost",
                    "budget_amount",
                    "actual_margin",
                    "planned_margin",
                )
            },
        ),
        cost_breakdown=[
            dict(cost_type=k, amount=v, records=counts[k])
            for k, v in data["cost_breakdown"].items()
        ],
        monthly_trend=[
            {k: float(v) if isinstance(v, Decimal) else v for k, v in months[m].items()}
            for m in sorted(months)
        ],
    )
