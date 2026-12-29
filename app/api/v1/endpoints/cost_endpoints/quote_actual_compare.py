"""售前估算 vs 立项预算 vs 实际成本三算对比。总数、明细、月度共用同一口径。"""

from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api import deps
from app.core.auth import check_permission
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.services.cost.controls import visible
from app.services.cost.cost_basis import actual_project_cost_filter
from app.services.cost.project_margin import (
    contract_bases,
    cost_check,
    margin,
    rounded,
    unreconciled,
)
from app.services.presale_budget_baseline import build_three_way_compare
from app.services.presale_budget_baseline.categories import money

router = APIRouter(dependencies=[Depends(deps.require_module("cost-finance"))])


def _authorize_cost_read(db: Session, user: User) -> None:
    if not any(
        check_permission(user, code, db)
        for code in ("cost:read", "cost:accounting:read")
    ):
        raise HTTPException(403, "需要成本查看权限")


def _rows(db, user, project_id=None):
    _authorize_cost_read(db, user)
    query = visible(db, user)
    if project_id:
        query = query.filter(Project.id == project_id)
    else:
        query = query.filter(Project.is_active.is_(True))
    projects = query.order_by(Project.id).all()
    contracts = contract_bases(db, projects)
    pending = unreconciled(db, projects)

    for p in projects:
        basis = contracts[p.id]
        three = build_three_way_compare(
            db, p, tenant_id=user.tenant_id, contract_net=basis.net
        )
        actual = money(three["actual_cost"])
        initiation = money(three["initiation_budget"])
        presale = money(three["presale_estimate"])
        # 兼容旧字段：budget_amount = 立项预算（未锁定时等于售前估算）
        budget = initiation if initiation > 0 else money(p.budget_amount or 0)
        problem = cost_check(p, actual, pending)
        # 无合同额且无三算数据时，列表跳过空项目
        if (
            project_id is None
            and not basis.gross
            and budget <= 0
            and actual <= 0
            and presale <= 0
        ):
            continue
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
            cost_note=problem or three.get("cost_note"),
            # 兼容旧列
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
            cost_breakdown=three.get("actual_by_category") or {},
            # 三算核心口径
            presale_estimate=presale,
            initiation_budget=initiation,
            initiation_adjustment=money(three["initiation_adjustment"]),
            execution_variance=money(three["execution_variance"]),
            presale_margin=three.get("presale_margin"),
            initiation_margin=three.get("initiation_margin"),
            margin_change_vs_presale=three.get("margin_change_vs_presale"),
            margin_change_vs_initiation=three.get("margin_change_vs_initiation"),
            initiation_locked=bool(three.get("initiation_locked")),
            presale_snapshot_id=three.get("presale_snapshot_id"),
            initiation_budget_id=three.get("initiation_budget_id"),
            source_quote_id=three.get("source_quote_id"),
            final_acceptance_cutoff_date=three.get("final_acceptance_cutoff_date"),
            post_acceptance_expense=money(three.get("post_acceptance_expense") or 0),
            selling_expense=money(three.get("selling_expense") or 0),
            category_breakdown=three.get("category_breakdown") or [],
            presale_by_category=three.get("presale_by_category") or {},
            initiation_by_category=three.get("initiation_by_category") or {},
            actual_by_category=three.get("actual_by_category") or {},
        )


@router.get("/list")
def compare_list(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    if not (
        check_permission(current_user, "cost:read", db)
        or check_permission(current_user, "cost:accounting:read", db)
    ):
        raise HTTPException(403, "需要成本查看权限")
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
            total_presale_estimate=total("presale_estimate"),
            total_initiation_budget=total("initiation_budget"),
            total_initiation_adjustment=total("initiation_adjustment"),
            total_execution_variance=total("execution_variance"),
            total_post_acceptance_expense=total("post_acceptance_expense"),
            overrun_count=sum(v["overrun"] is True for v in rows),
            overall_planned_margin=combined("budget_amount", "planned_margin"),
            overall_actual_margin=combined("actual_cost", "actual_margin"),
            overall_presale_margin=combined("presale_estimate", "presale_margin"),
            overall_initiation_margin=combined(
                "initiation_budget", "initiation_margin"
            ),
        ),
    )


@router.get("/{project_id}")
def compare_detail(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    if not (
        check_permission(current_user, "cost:read", db)
        or check_permission(current_user, "cost:accounting:read", db)
    ):
        raise HTTPException(403, "需要成本查看权限")
    data = next(_rows(db, current_user, project_id), None)
    if project_id <= 0 or not data:
        raise HTTPException(404, "未找到可查看项目")
    months = {}
    counts = defaultdict(int)
    # 月度趋势仍按 ACTUAL ProjectCost；终验后费用在三算中已单列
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
                    "presale_estimate",
                    "initiation_budget",
                    "initiation_adjustment",
                    "execution_variance",
                    "actual_margin",
                    "planned_margin",
                    "presale_margin",
                    "initiation_margin",
                    "margin_change_vs_presale",
                    "margin_change_vs_initiation",
                    "initiation_locked",
                    "final_acceptance_cutoff_date",
                    "post_acceptance_expense",
                    "selling_expense",
                )
            },
        ),
        cost_breakdown=[
            dict(cost_type=k, amount=v, records=counts.get(k, 0))
            for k, v in data["cost_breakdown"].items()
        ],
        category_breakdown=data["category_breakdown"],
        monthly_trend=[
            {k: float(v) if isinstance(v, Decimal) else v for k, v in months[m].items()}
            for m in sorted(months)
        ],
    )
