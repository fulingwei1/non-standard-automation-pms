# -*- coding: utf-8 -*-
"""成本偏差根因分析"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.models.project import Project, ProjectCost
from app.services.cost.cost_basis import actual_project_cost_filter

from app.services.cost.controls import visible
from app.api.v1.endpoints.cost_ledger import authorize
router = APIRouter()


def _load_cost_breakdowns(
    db: Session, project_ids: list[int]
) -> dict[int, dict[str, float]]:
    if not project_ids:
        return {}

    rows = db.execute(
        select(
            ProjectCost.project_id,
            ProjectCost.cost_type,
            func.sum(ProjectCost.amount).label("total"),
        )
        .filter(ProjectCost.project_id.in_(project_ids), actual_project_cost_filter())
        .group_by(ProjectCost.project_id, ProjectCost.cost_type)
    ).fetchall()
    breakdowns: dict[int, dict[str, float]] = {}
    for row in rows:
        breakdowns.setdefault(row.project_id, {})[row.cost_type] = float(row.total or 0)
    return breakdowns


@router.get("/summary", summary="全项目成本偏差汇总")
def variance_summary(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("project:read")),
) -> Any:
    authorize(db,current_user)
    rows = db.execute(
        select(
            Project.id,
            Project.project_name,
            Project.project_code,
            Project.product_category,
            Project.budget_amount,
        )
        .filter(Project.id.in_(visible(db,current_user).with_entities(Project.id)),Project.is_active.is_(True), Project.budget_amount > 0)
        .order_by(Project.id)
    ).fetchall()
    breakdowns_by_project = _load_cost_breakdowns(db, [r.id for r in rows])

    projects = []
    total_overrun = 0
    for r in rows:
        budget = float(r.budget_amount or 0)
        breakdown = breakdowns_by_project.get(r.id, {})
        actual = round(sum(breakdown.values()), 2)
        variance = round(actual - budget, 2)
        var_pct = round(variance / budget * 100, 2) if budget > 0 else 0

        if variance > 0:
            total_overrun += variance

        projects.append(
            {
                "project_id": r.id,
                "project_name": r.project_name,
                "project_code": r.project_code,
                "product_category": r.product_category,
                "budget": budget,
                "actual": actual,
                "variance": round(variance, 2),
                "variance_pct": var_pct,
                "overrun": variance > 0,
                "cost_breakdown": breakdown,
            }
        )

    overrun_projects = [p for p in projects if p["overrun"]]
    worst = max(projects, key=lambda x: x["variance_pct"]) if projects else None

    return {
        "summary": {
            "total_projects": len(projects),
            "overrun_count": len(overrun_projects),
            "on_budget_count": len(projects) - len(overrun_projects),
            "total_overrun_amount": round(total_overrun, 2),
            "worst_project": worst["project_name"] if worst else None,
            "worst_variance": worst["variance_pct"] if worst else 0,
        },
        "projects": projects,
    }


@router.get("/patterns", summary="跨项目偏差模式分析")
def variance_patterns(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("project:read")),
) -> Any:
    authorize(db,current_user)
    type_rows = (
        db.query(
            ProjectCost.cost_type,
            func.count(func.distinct(ProjectCost.project_id)).label("project_count"),
            func.sum(ProjectCost.amount).label("total_cost"),
            func.avg(ProjectCost.amount).label("avg_per_record"),
        )
        .join(Project, Project.id == ProjectCost.project_id)
        .filter(Project.id.in_(visible(db,current_user).with_entities(Project.id)),Project.is_active.is_(True), actual_project_cost_filter())
        .group_by(ProjectCost.cost_type)
        .order_by(func.sum(ProjectCost.amount).desc())
    )
    by_type = [
        {
            "cost_type": r.cost_type,
            "project_count": r.project_count,
            "total_cost": round(float(r.total_cost), 2),
            "avg_per_record": round(float(r.avg_per_record), 2),
        }
        for r in type_rows
    ]

    totals = (
        db.query(ProjectCost.project_id, func.sum(ProjectCost.amount).label("actual"))
        .filter(actual_project_cost_filter())
        .group_by(ProjectCost.project_id)
        .subquery()
    )
    avg_variance = func.avg(
        (func.coalesce(totals.c.actual, 0) - Project.budget_amount)
        * 100.0
        / Project.budget_amount
    )
    category_rows = (
        db.query(
            Project.product_category,
            func.count().label("project_count"),
            avg_variance.label("avg_variance"),
        )
        .outerjoin(totals, totals.c.project_id == Project.id)
        .filter(Project.id.in_(visible(db,current_user).with_entities(Project.id)),Project.is_active.is_(True), Project.budget_amount > 0)
        .group_by(Project.product_category)
        .order_by(avg_variance.desc())
    )
    by_category = [
        {
            "category": r.product_category or "未分类",
            "count": r.project_count,
            "avg_variance_pct": round(float(r.avg_variance), 2),
        }
        for r in category_rows
    ]

    # Insights
    insights = []
    if by_type:
        top = by_type[0]
        insights.append(
            f"💰 {top['cost_type']}成本占比最大，共¥{top['total_cost'] / 10000:.1f}万"
        )
    for cat in by_category:
        if cat["avg_variance_pct"] > 10:
            insights.append(
                f"⚠️ {cat['category']}类项目平均超支{cat['avg_variance_pct']}%"
            )
        elif cat["avg_variance_pct"] < -5:
            insights.append(
                f"✅ {cat['category']}类项目平均节余{abs(cat['avg_variance_pct'])}%"
            )

    return {
        "by_cost_type": by_type,
        "by_category": by_category,
        "insights": insights,
    }


@router.get("/{project_id}", summary="单项目偏差深度分析")
def variance_detail(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("project:read")),
    project_id: int,
) -> Any:
    authorize(db,current_user)
    p = db.execute(
        select(Project.project_name, Project.project_code, Project.budget_amount).where(
            Project.id.in_(visible(db,current_user).with_entities(Project.id)),Project.id == project_id
        )
    ).fetchone()
    if not p:
        raise HTTPException(status_code=404, detail="项目不存在")

    budget = float(p.budget_amount or 0)
    costs = db.query(ProjectCost).filter(
        ProjectCost.project_id == project_id, actual_project_cost_filter()
    )
    type_rows = (
        costs.with_entities(
            ProjectCost.cost_type,
            func.sum(ProjectCost.amount).label("total"),
            func.count().label("records"),
            func.min(ProjectCost.cost_date).label("first_date"),
            func.max(ProjectCost.cost_date).label("last_date"),
        )
        .group_by(ProjectCost.cost_type)
        .order_by(func.sum(ProjectCost.amount).desc())
        .all()
    )
    actual = float(sum(row.total for row in type_rows))
    breakdown = [
        {
            "cost_type": r.cost_type,
            "amount": float(r.total),
            "records": r.records,
            "pct_of_total": round(float(r.total) / actual * 100, 1)
            if actual > 0
            else 0,
            "first_date": r.first_date,
            "last_date": r.last_date,
        }
        for r in type_rows
    ]

    year, month = (
        extract("year", ProjectCost.cost_date),
        extract("month", ProjectCost.cost_date),
    )
    monthly_rows = (
        costs.with_entities(
            year.label("year"),
            month.label("month"),
            func.sum(ProjectCost.amount).label("total"),
        )
        .filter(ProjectCost.cost_date.isnot(None))
        .group_by(year, month)
        .order_by(year, month)
    )
    cumulative = 0
    monthly = []
    for r in monthly_rows:
        cumulative += float(r.total)
        monthly.append(
            {
                "month": f"{r.year:04d}-{r.month:02d}",
                "amount": float(r.total),
                "cumulative": round(cumulative, 2),
            }
        )

    top_costs = [
        {
            "cost_type": r.cost_type,
            "amount": float(r.amount),
            "description": r.description,
            "date": r.cost_date,
            "source": r.source_no,
        }
        for r in costs.order_by(ProjectCost.amount.desc(), ProjectCost.id.desc()).limit(
            5
        )
    ]

    return {
        "project": {
            "name": p.project_name,
            "code": p.project_code,
            "budget": budget,
            "actual": actual,
            "variance": round(actual - budget, 2),
            "variance_pct": round((actual - budget) / budget * 100, 2)
            if budget > 0
            else 0,
        },
        "cost_breakdown": breakdown,
        "monthly_trend": monthly,
        "top_costs": top_costs,
    }
