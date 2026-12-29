# -*- coding: utf-8 -*-
"""终验前主营业务成本（COGS）与终验后期间费用切分。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.project import FinancialProjectCost, Project, ProjectCost
from app.models.project_profit_accounting import ProjectPostAcceptanceExpense
from app.services.cost.cost_basis import (
    actual_project_cost_filter,
    additional_financial_filter,
)
from app.services.project_profit_accounting.constants import SELLING_COST_TYPES
from app.services.project_profit_accounting.cutoff import resolve_final_acceptance_cutoff
from app.services.project_profit_accounting.revenue import money


ZERO = Decimal("0.00")


def _upper(value: Optional[str]) -> str:
    return (value or "").upper()


def _is_selling_type(cost_type: Optional[str], cost_category: Optional[str]) -> bool:
    for token in (cost_type, cost_category):
        if not token:
            continue
        if _upper(token) in {_upper(x) for x in SELLING_COST_TYPES}:
            return True
        if token in SELLING_COST_TYPES:
            return True
    return False


def _source_key(source_type: Optional[str], source_id: Optional[int]) -> Optional[Tuple[str, int]]:
    if not source_type or source_id is None:
        return None
    return (_upper(source_type), int(source_id))


def split_project_costs(
    db: Session,
    project: Project,
    cutoff: Optional[date] = None,
) -> Dict[str, Any]:
    """
    按终验截止日硬切分：
    - 截止日及之前：计入 COGS（主营业务成本）
    - 截止日之后：计入终验后期间费用，不拉低毛利
    - 销售费用类财务成本单独归集，不计入 COGS
    """
    if cutoff is None:
        cutoff, _, source = resolve_final_acceptance_cutoff(db, project)
    else:
        source = "EXPLICIT"

    post_query = db.query(ProjectPostAcceptanceExpense).filter(
        ProjectPostAcceptanceExpense.project_id == project.id
    )
    if project.tenant_id is not None:
        post_query = post_query.filter(
            or_(
                ProjectPostAcceptanceExpense.tenant_id == project.tenant_id,
                ProjectPostAcceptanceExpense.tenant_id.is_(None),
            )
        )
    post_table_rows = post_query.all()
    sourced: Set[Tuple[str, int]] = set()
    for row in post_table_rows:
        key = _source_key(row.source_type, row.source_id)
        if key:
            sourced.add(key)

    cogs = ZERO
    post_total = ZERO
    selling = ZERO
    cogs_items: List[Dict[str, Any]] = []
    post_items: List[Dict[str, Any]] = []
    selling_items: List[Dict[str, Any]] = []

    for row in post_table_rows:
        amount = money(row.amount)
        if amount <= 0:
            continue
        post_total += amount
        post_items.append(
            {
                "source": "project_post_acceptance_expenses",
                "id": row.id,
                "cost_type": row.expense_type,
                "cost_category": row.expense_category,
                "amount": float(amount),
                "cost_date": row.expense_date.isoformat() if row.expense_date else None,
                "accounting_treatment": row.accounting_treatment,
            }
        )

    project_costs = (
        db.query(ProjectCost)
        .filter(ProjectCost.project_id == project.id, actual_project_cost_filter())
        .all()
    )
    for row in project_costs:
        amount = money(row.amount)
        if amount <= 0:
            continue
        key = _source_key(row.source_type, row.source_id)
        if key and key in sourced:
            continue
        event_date = row.cost_date
        item = {
            "source": "project_costs",
            "id": row.id,
            "cost_type": row.cost_type,
            "cost_category": row.cost_category,
            "amount": float(amount),
            "cost_date": event_date.isoformat() if event_date else None,
        }
        if cutoff and event_date and event_date > cutoff:
            post_total += amount
            post_items.append(item)
        else:
            cogs += amount
            cogs_items.append(item)

    financial_costs = (
        db.query(FinancialProjectCost)
        .filter(
            FinancialProjectCost.project_id == project.id,
            additional_financial_filter(),
        )
        .all()
    )
    for row in financial_costs:
        amount = money(row.amount)
        if amount <= 0:
            continue
        event_date = row.cost_date
        item = {
            "source": "financial_project_costs",
            "id": row.id,
            "cost_type": row.cost_type,
            "cost_category": row.cost_category,
            "amount": float(amount),
            "cost_date": event_date.isoformat() if event_date else None,
        }
        if _is_selling_type(row.cost_type, row.cost_category):
            selling += amount
            selling_items.append(item)
            continue
        if cutoff and event_date and event_date > cutoff:
            post_total += amount
            post_items.append(item)
        else:
            cogs += amount
            cogs_items.append(item)

    return {
        "cutoff_date": cutoff.isoformat() if cutoff else None,
        "cutoff_source": source if cutoff else "NOT_FINALIZED",
        "cogs_amount": float(cogs),
        "post_acceptance_amount": float(post_total),
        "selling_expense_amount": float(selling),
        "cogs_items": cogs_items,
        "post_acceptance_items": post_items,
        "selling_items": selling_items,
    }


def sum_cogs(db: Session, project: Project) -> Decimal:
    return money(split_project_costs(db, project)["cogs_amount"])


def sum_post_acceptance(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> Decimal:
    query = db.query(
        func.coalesce(func.sum(ProjectPostAcceptanceExpense.amount), 0)
    ).filter(ProjectPostAcceptanceExpense.project_id == project_id)
    if tenant_id is not None:
        query = query.filter(
            or_(
                ProjectPostAcceptanceExpense.tenant_id == tenant_id,
                ProjectPostAcceptanceExpense.tenant_id.is_(None),
            )
        )
    return money(query.scalar())
