# -*- coding: utf-8 -*-
"""Shared helpers for project cost basis semantics."""

from sqlalchemy import func

from app.models.project import ProjectCost

COST_BASIS_PLAN = "PLAN"
COST_BASIS_ACTUAL = "ACTUAL"


def actual_cost_basis_expr():
    """Treat legacy NULL cost_basis rows as ACTUAL for backwards compatibility."""
    return func.coalesce(func.upper(ProjectCost.cost_basis), COST_BASIS_ACTUAL)


def actual_project_cost_filter():
    return actual_cost_basis_expr() == COST_BASIS_ACTUAL


def sync_project_actual_cost(db, project_id: int) -> None:
    """在明细变更的同一事务中刷新主档，不把 PLAN 计入实际成本。"""
    from app.services.cost.cost_collection_service import CostCollectionService

    db.flush()
    CostCollectionService._recalculate_project_actual_cost(db, project_id)


def additional_financial_filter():
    """有对应业务原单的财务工时不再相加。没有对应原单的旧账仍保留。"""
    from sqlalchemy import and_, exists, or_, select, extract
    from sqlalchemy.orm import aliased
    from app.models.project import FinancialProjectCost as F

    P = aliased(ProjectCost)
    source = func.upper(func.coalesce(F.source_type, ""))
    same_employee = exists(
        select(P.id).where(
            P.project_id == F.project_id,
            P.source_id == F.user_id,
            P.source_type == "LABOR_COST",
            P.tenant_id.isnot_distinct_from(F.tenant_id),
            func.upper(func.coalesce(P.cost_basis, "ACTUAL")) == "ACTUAL",
            or_(
                P.source_no == ("TS#" + F.source_no),
                and_(
                    P.source_no.startswith("LABOR-"),
                    extract("year", P.cost_date) == extract("year", F.cost_date),
                    extract("month", P.cost_date) == extract("month", F.cost_date),
                ),
            ),
        )
    ).correlate(F)
    return and_(
        source.notin_(["POSTED_IMPORT", "VOID_IMPORT"]),
        or_(source != "TIMESHEET", ~same_employee),
    )
