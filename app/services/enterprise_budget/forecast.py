# -*- coding: utf-8 -*-
"""滚动预测（Rolling Forecast）。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetLine, EnterpriseBudgetPlan
from app.services.enterprise_budget.availability import get_or_create_threshold, line_snapshot
from app.services.enterprise_budget.constants import PERIOD_MONTH, PERIOD_YEAR, PLAN_ACTIVE
from app.services.enterprise_budget.money import ZERO, money


def _month_keys(fiscal_year: int) -> List[str]:
    return [f"{fiscal_year}-{str(m).zfill(2)}" for m in range(1, 13)]


def rolling_forecast(
    db: Session,
    tenant_id: int,
    *,
    fiscal_year: int,
    completed_months: int,
    department_id: Optional[int] = None,
    account_pool: Optional[str] = None,
) -> Dict[str, Any]:
    """基于已完成月份实际执行率推算全年预测达成与偏差。

    completed_months: 1–12，表示当年已完成月份数。
    """
    if completed_months < 0 or completed_months > 12:
        raise ValueError("completed_months 须在 0–12")

    threshold = get_or_create_threshold(db, tenant_id)
    plans_q = db.query(EnterpriseBudgetPlan).filter(
        EnterpriseBudgetPlan.tenant_id == tenant_id,
        EnterpriseBudgetPlan.fiscal_year == fiscal_year,
        EnterpriseBudgetPlan.status == PLAN_ACTIVE,
    )
    if department_id is not None:
        plans_q = plans_q.filter(EnterpriseBudgetPlan.department_id == department_id)
    plans = plans_q.all()
    plan_ids = [p.id for p in plans]
    if not plan_ids:
        return {
            "fiscal_year": fiscal_year,
            "completed_months": completed_months,
            "items": [],
            "summary": {
                "budget_total": ZERO,
                "actual_ytd": ZERO,
                "forecast_annual": ZERO,
                "variance": ZERO,
            },
        }

    lines_q = db.query(EnterpriseBudgetLine).filter(
        EnterpriseBudgetLine.tenant_id == tenant_id,
        EnterpriseBudgetLine.plan_id.in_(plan_ids),
    )
    if account_pool:
        lines_q = lines_q.filter(EnterpriseBudgetLine.account_pool == account_pool)
    lines = lines_q.all()

    month_keys = set(_month_keys(fiscal_year)[:completed_months])
    items: List[Dict[str, Any]] = []
    budget_total = ZERO
    actual_ytd = ZERO
    forecast_total = ZERO

    # 按科目池 + 部门聚合年度行；若仅有月度行则汇总
    by_pool: Dict[str, Dict[str, Any]] = {}
    for line in lines:
        plan = next(p for p in plans if p.id == line.plan_id)
        key = f"{plan.department_id or 0}:{line.account_pool}"
        bucket = by_pool.setdefault(
            key,
            {
                "department_id": plan.department_id,
                "department_name": plan.department_name or "公司级",
                "account_pool": line.account_pool,
                "budget": ZERO,
                "actual_ytd": ZERO,
                "month_actuals": [],
            },
        )
        if line.period_type == PERIOD_YEAR:
            bucket["budget"] += money(line.budget_amount)
            # 年度行的实际视作 YTD 全量（若同时有月度行则以月度为准）
            bucket["year_actual"] = money(line.actual_amount)
            bucket["year_line"] = line
        elif line.period_type == PERIOD_MONTH and line.period_key in month_keys:
            bucket["month_actuals"].append(money(line.actual_amount))
            bucket["budget"] += money(line.budget_amount)
        elif line.period_type == PERIOD_MONTH:
            bucket["budget"] += money(line.budget_amount)

    for bucket in by_pool.values():
        budget = money(bucket["budget"])
        if bucket["month_actuals"]:
            ytd = sum(bucket["month_actuals"], ZERO)
        else:
            ytd = money(bucket.get("year_actual", ZERO))
            # 无月度明细时，按完成月比例分摊年度实际
            if completed_months > 0 and completed_months < 12 and ytd > ZERO:
                # 若 year_actual 是累计已入账，直接用；否则按比例
                pass

        if completed_months == 0:
            forecast = budget
        elif completed_months >= 12:
            forecast = ytd
        else:
            avg_monthly = ytd / Decimal(completed_months)
            remaining = 12 - completed_months
            forecast = money(ytd + avg_monthly * Decimal(remaining))

        variance = money(forecast - budget)
        rate = ZERO if budget <= ZERO else money(ytd * Decimal(100) / budget)
        snap_signal = None
        if bucket.get("year_line"):
            snap_signal = line_snapshot(bucket["year_line"], threshold)["signal"]

        item = {
            "department_id": bucket["department_id"],
            "department_name": bucket["department_name"],
            "account_pool": bucket["account_pool"],
            "budget_amount": budget,
            "actual_ytd": money(ytd),
            "execution_rate_ytd": rate,
            "forecast_annual": forecast,
            "variance": variance,
            "signal": snap_signal,
        }
        items.append(item)
        budget_total += budget
        actual_ytd += money(ytd)
        forecast_total += forecast

    return {
        "fiscal_year": fiscal_year,
        "completed_months": completed_months,
        "items": items,
        "summary": {
            "budget_total": budget_total,
            "actual_ytd": actual_ytd,
            "forecast_annual": forecast_total,
            "variance": money(forecast_total - budget_total),
        },
    }


def department_board(
    db: Session,
    tenant_id: int,
    *,
    fiscal_year: int,
) -> List[Dict[str, Any]]:
    """部门执行进度红黄绿看板。"""
    threshold = get_or_create_threshold(db, tenant_id)
    plans = (
        db.query(EnterpriseBudgetPlan)
        .filter(
            EnterpriseBudgetPlan.tenant_id == tenant_id,
            EnterpriseBudgetPlan.fiscal_year == fiscal_year,
            EnterpriseBudgetPlan.status == PLAN_ACTIVE,
        )
        .all()
    )
    board: List[Dict[str, Any]] = []
    for plan in plans:
        lines = (
            db.query(EnterpriseBudgetLine)
            .filter(
                EnterpriseBudgetLine.plan_id == plan.id,
                EnterpriseBudgetLine.period_type == PERIOD_YEAR,
            )
            .all()
        )
        if not lines:
            lines = (
                db.query(EnterpriseBudgetLine)
                .filter(EnterpriseBudgetLine.plan_id == plan.id)
                .all()
            )
        budget = sum((money(ln.budget_amount) for ln in lines), ZERO)
        reserved = sum((money(ln.reserved_amount) for ln in lines), ZERO)
        actual = sum((money(ln.actual_amount) for ln in lines), ZERO)
        # 合成虚拟行快照算信号
        from app.models.enterprise_budget import EnterpriseBudgetLine as L

        pseudo = L(
            budget_amount=budget,
            reserved_amount=reserved,
            actual_amount=actual,
            account_pool="ALL",
            period_type=PERIOD_YEAR,
            period_key=str(fiscal_year),
            tenant_id=tenant_id,
            plan_id=plan.id,
        )
        snap = line_snapshot(pseudo, threshold)
        board.append(
            {
                "plan_id": plan.id,
                "plan_no": plan.plan_no,
                "scope_level": plan.scope_level,
                "department_id": plan.department_id,
                "department_name": plan.department_name or "公司级",
                "version_label": plan.version_label,
                "budget_amount": snap["budget_amount"],
                "reserved_amount": snap["reserved_amount"],
                "actual_amount": snap["actual_amount"],
                "available_amount": snap["available_amount"],
                "execution_rate": snap["execution_rate"],
                "signal": snap["signal"],
            }
        )
    return board
