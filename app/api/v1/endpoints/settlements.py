# -*- coding: utf-8 -*-
"""Project settlement compatibility endpoints used by the settlement page."""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api import deps
from app.models.project import Project, ProjectCost
from app.models.project.financial import ProjectPaymentPlan
from app.services.cost.project_margin import (
    contract_bases,
    unreconciled,
    cost_check,
    rounded,
    margin,
    ZERO,
)
from app.core import security
from app.services.cost.cost_basis import actual_project_cost_filter

router = APIRouter(
    dependencies=[
        Depends(deps.require_module("cost-finance")),
        Depends(security.require_permission("settlement:read")),
    ]
)


def _status_from_project(project: Project) -> tuple[str, str]:
    if project.final_payment_completed:
        return "SETTLED", "已结算"
    if project.invoice_issued:
        return "CONFIRMED", "已确认"
    if project.stage in {"S6", "S7", "CLOSING"}:
        return "PENDING", "待确认"
    return "DRAFT", "草稿"


def _project_cost_totals(
    db: Session, project_id: int, project_actual_cost: Any, *, tenant_id=None
) -> dict[str, Decimal]:
    # 兼容已有调用者，主档数只用于对账，不能当作一条新明细。
    return _totals(_costs(db, [project_id], tenant_id).get(project_id, []))


def _costs(db, project_ids, tenant_id):
    query = db.query(
        ProjectCost.project_id,
        ProjectCost.cost_type,
        ProjectCost.cost_category,
        func.sum(ProjectCost.amount).label("amount"),
    ).filter(ProjectCost.project_id.in_(project_ids), actual_project_cost_filter())
    if tenant_id is not None:
        query = query.filter(ProjectCost.tenant_id == tenant_id)
    by_project = defaultdict(list)
    for cost in query.group_by(
        ProjectCost.project_id, ProjectCost.cost_type, ProjectCost.cost_category
    ):
        by_project[cost.project_id].append(cost)
    return by_project


def _totals(costs):
    totals = {
        "materialCost": ZERO,
        "laborCost": ZERO,
        "outsourcingCost": ZERO,
        "expenseCost": ZERO,
        "otherCost": ZERO,
    }

    category_map = {
        "material": "materialCost",
        "材料": "materialCost",
        "物料": "materialCost",
        "bom": "materialCost",
        "purchase": "materialCost",
        "采购": "materialCost",
        "labor": "laborCost",
        "人工": "laborCost",
        "outsourcing": "outsourcingCost",
        "外协": "outsourcingCost",
        "travel": "expenseCost",
        "差旅": "expenseCost",
        "expense": "expenseCost",
        "费用": "expenseCost",
    }

    for cost in costs:
        raw_category = f"{cost.cost_type or ''} {cost.cost_category or ''}".lower()
        key = next(
            (
                target
                for marker, target in category_map.items()
                if marker in raw_category
            ),
            "otherCost",
        )
        totals[key] += cost.amount

    return totals


def _milestones(plans) -> tuple[list[dict[str, Any]], Decimal]:
    rows = []
    received_total = ZERO
    for plan in plans:
        actual_amount = plan.actual_amount or ZERO
        planned_amount = plan.planned_amount or ZERO
        received = actual_amount > 0 and actual_amount >= planned_amount
        received_total += actual_amount
        rows.append(
            {
                "name": plan.payment_name,
                "amount": planned_amount,
                "collected": actual_amount,
                "received": received,
                "receivedDate": plan.actual_date.isoformat()
                if plan.actual_date
                else None,
                "dueDate": plan.planned_date.isoformat() if plan.planned_date else None,
            }
        )
    return rows, received_total


def _rows(db: Session, user, project_id=None) -> list[dict[str, Any]]:
    from app.services.cost.controls import visible

    query = visible(db, user).filter(Project.is_active.is_(True))
    if project_id is not None:
        query = query.filter(Project.id == project_id)
    projects = query.order_by(Project.updated_at.desc(), Project.id.desc()).all()
    bases = contract_bases(db, projects)
    pending = unreconciled(db, projects)
    pids = [project.id for project in projects]
    by_project = _costs(db, pids, user.tenant_id)
    plans = defaultdict(list)
    for plan in (
        db.query(ProjectPaymentPlan)
        .filter(
            ProjectPaymentPlan.project_id.in_(pids),
            ProjectPaymentPlan.tenant_id == user.tenant_id,
        )
        .order_by(ProjectPaymentPlan.payment_no.asc())
    ):
        plans[plan.project_id].append(plan)
    rows = []
    for project in projects:
        basis = bases[project.id]
        contract = basis.contract
        contract_amount = basis.gross
        cost_totals = _totals(by_project[project.id])
        total_cost = rounded(sum(cost_totals.values()))
        issue = basis.reason or cost_check(project, total_cost, pending)
        gross_profit = None if issue else rounded(basis.net - total_cost)
        received_amount = (contract.received_amount or ZERO) if contract else ZERO
        milestones, milestone_received = _milestones(plans[project.id])
        if milestone_received > received_amount:
            received_amount = milestone_received
        receivable_amount = max(contract_amount - received_amount, ZERO)
        status, status_label = _status_from_project(project)
        settlement_date = project.final_payment_date or project.actual_end_date

        rows.append(
            {
                "id": project.id,
                "settlementNo": f"SET-{project.project_code}",
                "projectName": project.project_name,
                "customerName": project.customer_name or "未关联客户",
                "contractNo": (contract.contract_code if contract else None)
                or project.contract_no
                or "-",
                "contractAmount": round(contract_amount, 2),
                "materialCost": round(cost_totals["materialCost"], 2),
                "laborCost": round(cost_totals["laborCost"], 2),
                "outsourcingCost": round(cost_totals["outsourcingCost"], 2),
                "expenseCost": round(cost_totals["expenseCost"], 2),
                "otherCost": round(cost_totals["otherCost"], 2),
                "totalCost": total_cost,
                "grossProfit": gross_profit,
                "grossMargin": None if issue else margin(basis.net, total_cost),
                "marginNote": issue,
                "costNote": cost_check(project, total_cost, pending),
                "amountWithoutTax": basis.net,
                "receivedAmount": round(received_amount, 2),
                "receivableAmount": round(receivable_amount, 2),
                "status": status,
                "statusLabel": status_label,
                "settlementDate": settlement_date.isoformat()
                if settlement_date
                else None,
                "settledBy": project.pm_name or "项目经理",
                "milestones": milestones,
            }
        )

    return rows


@router.get("/settlements/statistics")
def get_settlement_statistics(
    db: Session = Depends(deps.get_db),
    current_user=Depends(security.get_current_active_user),
):
    rows = _rows(db, current_user)
    ready = [r for r in rows if r["grossProfit"] is not None]
    return {
        "totalContractAmount": sum(row["contractAmount"] for row in rows),
        "totalCost": sum(row["totalCost"] for row in rows),
        "totalProfit": sum(row["grossProfit"] for row in ready) if ready else None,
        "grossMargin": margin(
            sum(r["amountWithoutTax"] for r in ready),
            sum(r["totalCost"] for r in ready),
        ),
        "pendingCount": len(rows) - len(ready),
        "totalReceivable": sum(row["receivableAmount"] for row in rows),
        "count": len(rows),
    }


@router.get("/settlements")
def list_settlements(
    db: Session = Depends(deps.get_db),
    current_user=Depends(security.get_current_active_user),
):
    return _rows(db, current_user)


@router.get("/settlements/{settlement_id}")
def get_settlement(
    settlement_id: int,
    db: Session = Depends(deps.get_db),
    current_user=Depends(security.get_current_active_user),
):
    for row in _rows(db, current_user, settlement_id):
        if row["id"] == settlement_id:
            return row
    raise HTTPException(status_code=404, detail="结算单不存在")
