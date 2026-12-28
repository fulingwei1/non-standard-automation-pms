# -*- coding: utf-8 -*-
"""
售后质保成本独立归集。

质保内费用记为 WARRANTY_*，过保收费记为 BILLABLE_*，
写入独立售后台账，并以 source_module=after_sales 同步 ProjectCost，
避免混入生产成本 MATERIAL。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.after_sales import AfterSalesCostEntry, AfterSalesSpareIssue
from app.models.project.financial import ProjectCost


def _to_decimal(value, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def post_after_sales_cost(
    db: Session,
    *,
    project_id: int,
    amount: Decimal,
    cost_category: str,
    is_warranty: bool,
    source_type: str,
    source_id: int,
    source_no: Optional[str] = None,
    description: Optional[str] = None,
    cost_date: Optional[date] = None,
    tenant_id: Optional[int] = None,
    field_service_id: Optional[int] = None,
    ticket_id: Optional[int] = None,
    created_by: Optional[int] = None,
) -> AfterSalesCostEntry:
    """写入售后成本台账，并同步到 ProjectCost（独立类型，不进生产物料成本）。"""
    amount_value = _to_decimal(amount)
    cost_type = "WARRANTY" if is_warranty else "AFTER_SALES_BILLABLE"
    entry = AfterSalesCostEntry(
        tenant_id=tenant_id,
        project_id=project_id,
        field_service_id=field_service_id,
        ticket_id=ticket_id,
        cost_type=cost_type,
        cost_category=cost_category,
        amount=amount_value,
        is_warranty=bool(is_warranty),
        source_type=source_type,
        source_id=source_id,
        source_no=source_no,
        cost_date=cost_date or date.today(),
        description=description,
        created_by=created_by,
    )
    db.add(entry)
    db.flush()

    existing = (
        db.query(ProjectCost)
        .filter(
            ProjectCost.project_id == project_id,
            ProjectCost.source_module == "after_sales",
            ProjectCost.source_type == source_type,
            ProjectCost.source_id == source_id,
            ProjectCost.cost_category == cost_category,
        )
        .first()
    )
    if existing:
        existing.amount = amount_value
        existing.cost_type = cost_type
        existing.cost_date = entry.cost_date
        existing.description = description
        existing.tenant_id = tenant_id if existing.tenant_id is None else existing.tenant_id
        db.add(existing)
    else:
        db.add(
            ProjectCost(
                tenant_id=tenant_id,
                project_id=project_id,
                cost_type=cost_type,
                cost_category=cost_category,
                cost_basis="ACTUAL",
                source_module="after_sales",
                source_type=source_type,
                source_id=source_id,
                source_no=source_no,
                amount=amount_value,
                cost_date=entry.cost_date,
                description=description,
                created_by=created_by,
            )
        )
    return entry


def record_spare_issue_and_costs(
    db: Session,
    *,
    project_id: int,
    part,
    quantity: int,
    unit_price: Decimal,
    is_warranty: bool,
    field_service_id: Optional[int] = None,
    ticket_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
    issued_by: Optional[int] = None,
) -> dict[str, Any]:
    """记录备件领用台账，并归集质保/过保成本。"""
    qty = int(quantity)
    price = _to_decimal(unit_price)
    total = price * Decimal(qty)
    issue = AfterSalesSpareIssue(
        tenant_id=tenant_id,
        project_id=project_id,
        spare_part_id=part.id,
        field_service_id=field_service_id,
        ticket_id=ticket_id,
        part_no=part.part_no,
        part_name=part.part_name,
        quantity=qty,
        unit_price=price,
        total_amount=total,
        is_warranty=bool(is_warranty),
        cost_bucket="WARRANTY_PARTS" if is_warranty else "BILLABLE_PARTS",
        issued_by=issued_by,
        issued_at=datetime.now(),
    )
    db.add(issue)
    db.flush()

    entry = post_after_sales_cost(
        db,
        project_id=project_id,
        amount=total,
        cost_category=issue.cost_bucket,
        is_warranty=is_warranty,
        source_type="after_sales_spare_issue",
        source_id=issue.id,
        source_no=part.part_no,
        description=f"售后领用备件 {part.part_name} × {qty}",
        cost_date=date.today(),
        tenant_id=tenant_id,
        field_service_id=field_service_id,
        ticket_id=ticket_id,
        created_by=issued_by,
    )
    return {"issue": issue, "cost_entry": entry, "total_amount": total}


def summarize_warranty_costs(db: Session, project_id: int) -> dict[str, Any]:
    """汇总项目售后质保成本与过保收费，供 IPO 质保费用核查。"""
    rows = (
        db.query(
            AfterSalesCostEntry.cost_type,
            AfterSalesCostEntry.cost_category,
            func.coalesce(func.sum(AfterSalesCostEntry.amount), 0),
        )
        .filter(AfterSalesCostEntry.project_id == project_id)
        .group_by(AfterSalesCostEntry.cost_type, AfterSalesCostEntry.cost_category)
        .all()
    )
    warranty_total = Decimal("0")
    billable_total = Decimal("0")
    by_category: dict[str, float] = {}
    for cost_type, cost_category, amount in rows:
        amount_value = _to_decimal(amount)
        by_category[cost_category or "OTHER"] = float(amount_value)
        if cost_type == "WARRANTY":
            warranty_total += amount_value
        else:
            billable_total += amount_value
    return {
        "project_id": project_id,
        "warranty_expense_total": float(warranty_total),
        "billable_revenue_or_charge_total": float(billable_total),
        "by_category": by_category,
    }
