# -*- coding: utf-8 -*-
"""
售后质保费用独立归集（会计口径）。

企业会计准则 / 北交所 IPO：
- 质保内备件、差旅、返修属于期间费用或冲减预计负债，**禁止**写入 ProjectCost
  （不得进入主营业务成本、不得拉低项目毛利）。
- 过保向客户收取的 service_fee 属于**售后收入**，不是成本支出。
- 统一沉淀在 after_sales_cost_entries，供净利润 / 销售费用 / 预计负债结转读取。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.after_sales import AfterSalesCostEntry, AfterSalesSpareIssue

ENTRY_TYPE_EXPENSE = "EXPENSE"
ENTRY_TYPE_REVENUE = "REVENUE"

EXPENSE_CATEGORY_WARRANTY = "WARRANTY_EXPENSE"
EXPENSE_CATEGORY_AFTER_SALES = "AFTER_SALES_EXPENSE"
REVENUE_CATEGORY_AFTER_SALES = "AFTER_SALES_REVENUE"

# 现场服务创建时登记的备件预估；一旦出现真实出库明细即被替代
FIELD_SERVICE_PARTS_ESTIMATE_SOURCE = "after_sales_field_service_parts"


def _to_decimal(value, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def _resolve_expense_category(*, is_warranty: bool, entry_type: str) -> str:
    if entry_type == ENTRY_TYPE_REVENUE:
        return REVENUE_CATEGORY_AFTER_SALES
    return EXPENSE_CATEGORY_WARRANTY if is_warranty else EXPENSE_CATEGORY_AFTER_SALES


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
    entry_type: str = ENTRY_TYPE_EXPENSE,
    expense_category: Optional[str] = None,
) -> AfterSalesCostEntry:
    """
    写入售后独立台账。

    注意：绝不同步 ProjectCost，避免污染项目毛利 / actual_cost。
    """
    amount_value = _to_decimal(amount)
    normalized_entry_type = (
        ENTRY_TYPE_REVENUE if entry_type == ENTRY_TYPE_REVENUE else ENTRY_TYPE_EXPENSE
    )
    resolved_expense_category = expense_category or _resolve_expense_category(
        is_warranty=is_warranty,
        entry_type=normalized_entry_type,
    )
    # 兼容旧字段命名：cost_type 仍区分质保/过保口径
    if normalized_entry_type == ENTRY_TYPE_REVENUE:
        cost_type = "AFTER_SALES_REVENUE"
    else:
        cost_type = "WARRANTY" if is_warranty else "AFTER_SALES_EXPENSE"

    existing = (
        db.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.project_id == project_id,
            AfterSalesCostEntry.source_type == source_type,
            AfterSalesCostEntry.source_id == source_id,
            AfterSalesCostEntry.cost_category == cost_category,
            AfterSalesCostEntry.entry_type == normalized_entry_type,
        )
        .first()
    )
    if existing:
        existing.amount = amount_value
        existing.cost_type = cost_type
        existing.expense_category = resolved_expense_category
        existing.is_warranty = bool(is_warranty)
        existing.source_no = source_no
        existing.cost_date = cost_date or existing.cost_date or date.today()
        existing.description = description
        existing.field_service_id = field_service_id or existing.field_service_id
        existing.ticket_id = ticket_id or existing.ticket_id
        if existing.tenant_id is None:
            existing.tenant_id = tenant_id
        db.add(existing)
        db.flush()
        return existing

    entry = AfterSalesCostEntry(
        tenant_id=tenant_id,
        project_id=project_id,
        field_service_id=field_service_id,
        ticket_id=ticket_id,
        entry_type=normalized_entry_type,
        expense_category=resolved_expense_category,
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
    return entry


def void_field_service_parts_estimates(
    db: Session,
    *,
    field_service_id: int,
) -> int:
    """真实备件出库后，作废现场服务单上的手工预估备件成本，防止重复入账。"""
    estimates = (
        db.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.field_service_id == field_service_id,
            AfterSalesCostEntry.source_type == FIELD_SERVICE_PARTS_ESTIMATE_SOURCE,
            AfterSalesCostEntry.entry_type == ENTRY_TYPE_EXPENSE,
        )
        .all()
    )
    voided = 0
    for estimate in estimates:
        if _to_decimal(estimate.amount) == 0:
            continue
        estimate.amount = Decimal("0")
        estimate.description = (
            f"{estimate.description or '备件预估'} [superseded_by_spare_issue]"
        )
        db.add(estimate)
        voided += 1
    return voided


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
    """记录备件领用台账，并以真实出库替代现场服务预估备件成本。"""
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

    voided_estimates = 0
    if field_service_id is not None:
        voided_estimates = void_field_service_parts_estimates(
            db, field_service_id=field_service_id
        )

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
        entry_type=ENTRY_TYPE_EXPENSE,
        expense_category=(
            EXPENSE_CATEGORY_WARRANTY if is_warranty else EXPENSE_CATEGORY_AFTER_SALES
        ),
    )
    return {
        "issue": issue,
        "cost_entry": entry,
        "total_amount": total,
        "voided_parts_estimates": voided_estimates,
    }


def summarize_warranty_costs(db: Session, project_id: int) -> dict[str, Any]:
    """汇总售后费用支出与收费收入（互不混加）。"""
    rows = (
        db.query(
            AfterSalesCostEntry.entry_type,
            AfterSalesCostEntry.expense_category,
            AfterSalesCostEntry.cost_category,
            func.coalesce(func.sum(AfterSalesCostEntry.amount), 0),
        )
        .filter(AfterSalesCostEntry.project_id == project_id)
        .group_by(
            AfterSalesCostEntry.entry_type,
            AfterSalesCostEntry.expense_category,
            AfterSalesCostEntry.cost_category,
        )
        .all()
    )

    warranty_expense_total = Decimal("0")
    after_sales_expense_total = Decimal("0")
    after_sales_revenue_total = Decimal("0")
    expense_by_category: dict[str, float] = {}
    revenue_by_category: dict[str, float] = {}

    for entry_type, expense_category, cost_category, amount in rows:
        amount_value = _to_decimal(amount)
        if amount_value == 0:
            continue
        bucket = cost_category or "OTHER"
        if entry_type == ENTRY_TYPE_REVENUE or expense_category == REVENUE_CATEGORY_AFTER_SALES:
            after_sales_revenue_total += amount_value
            revenue_by_category[bucket] = float(
                _to_decimal(revenue_by_category.get(bucket, 0)) + amount_value
            )
            continue

        expense_by_category[bucket] = float(
            _to_decimal(expense_by_category.get(bucket, 0)) + amount_value
        )
        if expense_category == EXPENSE_CATEGORY_WARRANTY or (
            expense_category is None and str(cost_category or "").startswith("WARRANTY_")
        ):
            warranty_expense_total += amount_value
        else:
            after_sales_expense_total += amount_value

    return {
        "project_id": project_id,
        "warranty_expense_total": float(warranty_expense_total),
        "after_sales_expense_total": float(after_sales_expense_total),
        "after_sales_revenue_total": float(after_sales_revenue_total),
        # 兼容旧字段：仅表示过保收费收入，不再混入过保备件/差旅成本
        "billable_revenue_or_charge_total": float(after_sales_revenue_total),
        "expense_by_category": expense_by_category,
        "revenue_by_category": revenue_by_category,
        "by_category": {**expense_by_category, **revenue_by_category},
    }
