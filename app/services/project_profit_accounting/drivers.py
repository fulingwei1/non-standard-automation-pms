# -*- coding: utf-8 -*-
"""三费分摊驱动因子：收入占比、工时占比、资金占用占比。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project.financial import ProjectPaymentPlan
from app.models.timesheet import Timesheet
from app.services.project_profit_accounting.cogs import split_project_costs
from app.services.project_profit_accounting.cutoff import resolve_final_acceptance_cutoff
from app.services.project_profit_accounting.revenue import money, resolve_revenue_ex_tax


ZERO = Decimal("0.00")


def _share(part: Decimal, total: Decimal) -> Decimal:
    if total <= 0:
        return ZERO
    return money(part * Decimal("100") / total) / Decimal("100")


def project_approved_hours(
    db: Session,
    project_id: int,
    tenant_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Decimal:
    query = db.query(func.coalesce(func.sum(Timesheet.hours), 0)).filter(
        Timesheet.project_id == project_id,
        Timesheet.status == "APPROVED",
    )
    if tenant_id is not None:
        query = query.filter(
            or_(Timesheet.tenant_id == tenant_id, Timesheet.tenant_id.is_(None))
        )
    if start_date:
        query = query.filter(Timesheet.work_date >= start_date)
    if end_date:
        query = query.filter(Timesheet.work_date <= end_date)
    return money(query.scalar())


def project_capital_occupation(db: Session, project: Project) -> Dict[str, Any]:
    """
    资金占用 = max(0, 在制存货/未结转COGS + 应收账款 − 预收/合同负债)
    - 未终验：在制 = 当期可归集实际成本（未结转 COGS）
    - 已终验：在制 = 0（主营业务成本已结转）
    - 应收账款 = max(0, 开票额 − 实收额)
    - 预收/合同负债 = 预收款（ADVANCE）实收额
    """
    cutoff, _, _ = resolve_final_acceptance_cutoff(db, project)
    cost_split = split_project_costs(db, project, cutoff=cutoff)
    wip = ZERO if cutoff else money(cost_split["cogs_amount"])

    payment_rows = (
        db.query(ProjectPaymentPlan)
        .filter(ProjectPaymentPlan.project_id == project.id)
        .all()
    )
    invoiced = ZERO
    received = ZERO
    advance = ZERO
    for row in payment_rows:
        invoiced += money(row.invoice_amount)
        received += money(row.actual_amount)
        if (row.payment_type or "").upper() == "ADVANCE":
            advance += money(row.actual_amount)
    ar = money(max(invoiced - received, ZERO))
    capital = money(max(wip + ar - advance, ZERO))
    return {
        "wip_or_unsettled_cogs": float(wip),
        "accounts_receivable": float(ar),
        "advance_or_contract_liability": float(advance),
        "capital_occupation": float(capital),
        "has_cutoff": cutoff is not None,
    }


def collect_project_drivers(
    db: Session,
    projects: List[Project],
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[int, Dict[str, Any]]:
    """汇总各项目收入/工时/资金占用及占比。"""
    rows: Dict[int, Dict[str, Any]] = {}
    total_revenue = ZERO
    total_hours = ZERO
    total_capital = ZERO

    for project in projects:
        revenue = resolve_revenue_ex_tax(db, project).revenue_ex_tax
        hours = project_approved_hours(
            db, project.id, project.tenant_id, start_date, end_date
        )
        capital_info = project_capital_occupation(db, project)
        capital = money(capital_info["capital_occupation"])
        rows[project.id] = {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "revenue_ex_tax": revenue,
            "hours": hours,
            "capital": capital,
            "capital_detail": capital_info,
        }
        total_revenue += revenue
        total_hours += hours
        total_capital += capital

    capital_fallback_to_revenue = total_capital <= 0
    for pid, row in rows.items():
        row["revenue_share"] = float(_share(row["revenue_ex_tax"], total_revenue))
        row["hours_share"] = float(_share(row["hours"], total_hours))
        if capital_fallback_to_revenue:
            row["capital_share"] = row["revenue_share"]
            row["capital_share_fallback"] = "REVENUE"
            row["capital_share_note"] = "全部项目资金占用为 0，已安全回退按不含税收入占比"
        else:
            row["capital_share"] = float(_share(row["capital"], total_capital))
            row["capital_share_fallback"] = None
            row["capital_share_note"] = None
        row["revenue_ex_tax"] = float(row["revenue_ex_tax"])
        row["hours"] = float(row["hours"])
        row["capital"] = float(row["capital"])

    return {
        "projects": rows,
        "totals": {
            "revenue_ex_tax": float(total_revenue),
            "hours": float(total_hours),
            "capital": float(total_capital),
            "capital_fallback_to_revenue": capital_fallback_to_revenue,
        },
    }
