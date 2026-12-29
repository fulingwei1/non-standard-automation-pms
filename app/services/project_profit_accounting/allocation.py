# -*- coding: utf-8 -*-
"""项目期间费用分摊。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project_profit_accounting import ProjectPeriodExpenseAllocation
from app.services.project_profit_accounting.constants import (
    EXPENSE_CLASS_ADMIN,
    EXPENSE_CLASS_FINANCE,
    EXPENSE_CLASS_RD,
    EXPENSE_CLASS_SELLING,
    EXPENSE_CLASS_TAX,
)
from app.services.project_profit_accounting.revenue import money


ZERO = Decimal("0.00")
ALLOWED_CLASSES = {
    EXPENSE_CLASS_ADMIN,
    EXPENSE_CLASS_RD,
    EXPENSE_CLASS_FINANCE,
    EXPENSE_CLASS_SELLING,
    EXPENSE_CLASS_TAX,
}
ALLOWED_METHODS = {"REVENUE", "HOURS", "LABOR", "MANUAL"}


def add_allocation(
    db: Session,
    *,
    tenant_id: int,
    project_id: int,
    expense_class: str,
    amount: Decimal,
    allocation_method: str = "MANUAL",
    allocation_period: Optional[str] = None,
    description: Optional[str] = None,
    created_by: Optional[int] = None,
) -> ProjectPeriodExpenseAllocation:
    expense_class = (expense_class or "").upper()
    allocation_method = (allocation_method or "MANUAL").upper()
    if expense_class not in ALLOWED_CLASSES:
        raise ValueError(f"不支持的费用类别: {expense_class}")
    if allocation_method not in ALLOWED_METHODS:
        raise ValueError(f"不支持的分摊方法: {allocation_method}")
    amount = money(amount)
    if amount <= 0:
        raise ValueError("分摊金额必须为正数")
    row = ProjectPeriodExpenseAllocation(
        tenant_id=tenant_id,
        project_id=project_id,
        expense_class=expense_class,
        allocation_method=allocation_method,
        amount=amount,
        allocation_period=allocation_period,
        description=description,
        created_by=created_by,
    )
    db.add(row)
    db.flush()
    return row


def summarize_allocations(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> Dict[str, Any]:
    query = db.query(
        ProjectPeriodExpenseAllocation.expense_class,
        func.coalesce(func.sum(ProjectPeriodExpenseAllocation.amount), 0),
    ).filter(ProjectPeriodExpenseAllocation.project_id == project_id)
    if tenant_id is not None:
        query = query.filter(ProjectPeriodExpenseAllocation.tenant_id == tenant_id)
    by_class = {
        cls: money(total) for cls, total in query.group_by(ProjectPeriodExpenseAllocation.expense_class)
    }
    selling = by_class.get(EXPENSE_CLASS_SELLING, ZERO)
    tax = by_class.get(EXPENSE_CLASS_TAX, ZERO)
    allocated = (
        by_class.get(EXPENSE_CLASS_ADMIN, ZERO)
        + by_class.get(EXPENSE_CLASS_RD, ZERO)
        + by_class.get(EXPENSE_CLASS_FINANCE, ZERO)
    )
    return {
        "by_class": {k: float(v) for k, v in by_class.items()},
        "selling_allocated": selling,
        "tax_surcharge": tax,
        "period_allocated": allocated,
        "total": selling + tax + allocated,
    }


def list_allocations(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    query = db.query(ProjectPeriodExpenseAllocation).filter(
        ProjectPeriodExpenseAllocation.project_id == project_id
    )
    if tenant_id is not None:
        query = query.filter(ProjectPeriodExpenseAllocation.tenant_id == tenant_id)
    rows = query.order_by(ProjectPeriodExpenseAllocation.id.asc()).all()
    return [
        {
            "id": r.id,
            "expense_class": r.expense_class,
            "allocation_method": r.allocation_method,
            "amount": float(money(r.amount)),
            "allocation_period": r.allocation_period,
            "description": r.description,
        }
        for r in rows
    ]
