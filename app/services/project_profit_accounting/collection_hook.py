# -*- coding: utf-8 -*-
"""成本归集终验后切分钩子：禁止混入主营业务成本。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project import Project, ProjectCost
from app.models.project_profit_accounting import ProjectPostAcceptanceExpense
from app.services.project_profit_accounting.constants import TREATMENT_SELLING
from app.services.project_profit_accounting.cutoff import (
    is_post_acceptance,
    resolve_final_acceptance_cutoff,
)
from app.services.project_profit_accounting.revenue import money
from app.services.project_profit_accounting.warranty import offset_with_expense


def _find_post_expense(
    db: Session,
    source_type: str,
    source_id: int,
    project_id: Optional[int] = None,
) -> Optional[ProjectPostAcceptanceExpense]:
    conditions = [
        func.upper(ProjectPostAcceptanceExpense.source_type) == source_type.upper(),
        ProjectPostAcceptanceExpense.source_id == source_id,
    ]
    if project_id is not None:
        conditions.append(ProjectPostAcceptanceExpense.project_id == project_id)
    return db.query(ProjectPostAcceptanceExpense).filter(*conditions).first()


def should_route_to_period_expense(
    db: Session,
    project_id: int,
    event_date: Optional[date],
) -> bool:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return False
    return is_post_acceptance(db, project, event_date)


def record_post_acceptance_expense(
    db: Session,
    *,
    project: Project,
    expense_type: str,
    amount: Decimal,
    expense_date: date,
    expense_category: Optional[str] = None,
    tax_amount: Optional[Decimal] = None,
    source_module: Optional[str] = None,
    source_type: Optional[str] = None,
    source_id: Optional[int] = None,
    source_no: Optional[str] = None,
    description: Optional[str] = None,
    created_by: Optional[int] = None,
    apply_provision_offset: bool = True,
) -> ProjectPostAcceptanceExpense:
    """写入终验后期间费用，并优先冲减预计负债。"""
    if project.tenant_id is None:
        raise ValueError("项目缺少租户，无法记入终验后期间费用")
    cutoff, _, _ = resolve_final_acceptance_cutoff(db, project)
    amount = money(amount)
    tax_amount = money(tax_amount)

    existing = None
    if source_type and source_id is not None:
        existing = _find_post_expense(db, source_type, source_id, project.id)

    if existing:
        row = existing
        row.expense_type = expense_type
        row.expense_category = expense_category
        row.amount = amount
        row.tax_amount = tax_amount
        row.expense_date = expense_date
        row.cutoff_date = cutoff
        row.source_module = source_module
        row.source_no = source_no
        row.description = description
        if created_by is not None:
            row.created_by = created_by
    else:
        row = ProjectPostAcceptanceExpense(
            tenant_id=project.tenant_id,
            project_id=project.id,
            expense_type=expense_type,
            expense_category=expense_category,
            accounting_treatment=TREATMENT_SELLING,
            amount=amount,
            tax_amount=tax_amount,
            expense_date=expense_date,
            cutoff_date=cutoff,
            source_module=source_module,
            source_type=source_type,
            source_id=source_id,
            source_no=source_no,
            description=description,
            created_by=created_by,
        )
        db.add(row)
    db.flush()

    if apply_provision_offset:
        offset_with_expense(db, row, created_by=created_by)
    return row


def redirect_or_keep_project_cost(
    db: Session,
    *,
    project_id: int,
    cost_date: Optional[date],
    cost_type: str,
    amount: Decimal,
    tax_amount: Optional[Decimal] = None,
    cost_category: Optional[str] = None,
    source_module: Optional[str] = None,
    source_type: Optional[str] = None,
    source_id: Optional[int] = None,
    source_no: Optional[str] = None,
    description: Optional[str] = None,
    created_by: Optional[int] = None,
    existing_cost: Optional[ProjectCost] = None,
) -> Dict[str, Any]:
    """
    若已终验且发生日晚于截止日：写入期间费用表，并移除/不写入 project_costs。
    返回 {"routed": True, "expense": ...} 或 {"routed": False}。
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project or not should_route_to_period_expense(db, project_id, cost_date):
        return {"routed": False}

    if existing_cost is not None:
        db.delete(existing_cost)
        db.flush()

    expense = record_post_acceptance_expense(
        db,
        project=project,
        expense_type=cost_type or "OTHER",
        amount=amount,
        expense_date=cost_date or date.today(),
        expense_category=cost_category or "AFTER_SALES",
        tax_amount=tax_amount,
        source_module=source_module,
        source_type=source_type,
        source_id=source_id,
        source_no=source_no,
        description=description,
        created_by=created_by,
    )
    return {"routed": True, "expense": expense, "expense_id": expense.id}
