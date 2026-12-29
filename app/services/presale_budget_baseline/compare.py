# -*- coding: utf-8 -*-
"""售前估算 vs 立项预算 vs 实际成本（主营 COGS）三算对比。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.services.presale_budget_baseline.categories import (
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    amounts_from_items,
    empty_category_amounts,
    map_actual_category,
    money,
)
from app.services.presale_budget_baseline.initiation import (
    get_initiation_budget,
    get_project_snapshot,
)
from app.services.project_profit_accounting.cogs import split_project_costs
from app.services.cost.project_margin import margin


def _float_map(values: Dict[str, Decimal]) -> Dict[str, float]:
    return {k: float(money(v)) for k, v in values.items()}


def _category_rows(
    presale: Dict[str, Decimal],
    initiation: Dict[str, Decimal],
    actual: Dict[str, Decimal],
) -> List[Dict[str, Any]]:
    rows = []
    for code in CATEGORY_ORDER:
        p = money(presale.get(code, 0))
        i = money(initiation.get(code, 0))
        a = money(actual.get(code, 0))
        if p == 0 and i == 0 and a == 0:
            continue
        rows.append(
            {
                "cost_category": code,
                "cost_item": CATEGORY_LABELS.get(code, code),
                "presale_estimate": p,
                "initiation_budget": i,
                "actual_cost": a,
                "initiation_adjustment": i - p,
                "execution_variance": a - i,
            }
        )
    return rows


def build_three_way_compare(
    db: Session,
    project: Project,
    *,
    tenant_id: Optional[int] = None,
    contract_net: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """
    三算口径：
    - 售前估算：冻结快照（无快照时回退 0）
    - 立项预算：已锁定立项基线；未锁定则等于售前估算（历史兼容）
    - 实际成本：终验前主营业务成本 COGS（终验后材料/售后期间费用单列，不扣毛利）
    """
    tid = tenant_id if tenant_id is not None else project.tenant_id
    snapshot = get_project_snapshot(db, project_id=project.id, tenant_id=tid)
    budget = get_initiation_budget(db, project_id=project.id, tenant_id=tid)

    presale_by_cat = empty_category_amounts()
    presale_total = Decimal("0.00")
    if snapshot:
        presale_by_cat = amounts_from_items(snapshot.items, amount_key="amount")
        presale_total = money(snapshot.total_amount)

    initiation_by_cat = empty_category_amounts()
    initiation_locked = bool(budget and budget.is_initiation_baseline)
    if budget and (initiation_locked or budget.items):
        initiation_by_cat = amounts_from_items(
            budget.items, amount_key="budget_amount"
        )
        initiation_total = money(budget.total_amount)
    else:
        # 未调整则立项预算等于售前估算
        initiation_by_cat = dict(presale_by_cat)
        initiation_total = presale_total
        if initiation_total == 0 and project.budget_amount:
            initiation_total = money(project.budget_amount)

    split = split_project_costs(db, project)
    actual_by_cat = empty_category_amounts()
    for item in split.get("cogs_items") or []:
        code = map_actual_category(item.get("cost_type"), item.get("cost_category"))
        actual_by_cat[code] = actual_by_cat.get(code, Decimal("0.00")) + money(
            item.get("amount")
        )
    actual_total = money(split.get("cogs_amount"))
    post_acceptance = money(split.get("post_acceptance_amount"))
    selling_expense = money(split.get("selling_expense_amount"))

    net = money(contract_net) if contract_net is not None else None
    presale_margin = margin(net, presale_total) if net is not None else None
    initiation_margin = margin(net, initiation_total) if net is not None else None
    actual_margin = margin(net, actual_total) if net is not None else None

    return {
        "project_id": project.id,
        "project_code": project.project_code,
        "project_name": project.project_name,
        "stage": project.stage,
        "presale_estimate": presale_total,
        "initiation_budget": initiation_total,
        "actual_cost": actual_total,
        "initiation_adjustment": initiation_total - presale_total,
        "execution_variance": actual_total - initiation_total,
        "presale_margin": presale_margin,
        "initiation_margin": initiation_margin,
        "actual_margin": actual_margin,
        "margin_change_vs_presale": (
            actual_margin - presale_margin
            if actual_margin is not None and presale_margin is not None
            else None
        ),
        "margin_change_vs_initiation": (
            actual_margin - initiation_margin
            if actual_margin is not None and initiation_margin is not None
            else None
        ),
        "initiation_locked": initiation_locked,
        "presale_snapshot_id": snapshot.id if snapshot else None,
        "initiation_budget_id": budget.id if budget else None,
        "source_quote_id": (
            snapshot.quote_id
            if snapshot
            else (budget.source_quote_id if budget else None)
        ),
        "final_acceptance_cutoff_date": split.get("cutoff_date"),
        "post_acceptance_expense": post_acceptance,
        "selling_expense": selling_expense,
        "cost_note": None,
        "category_breakdown": _category_rows(
            presale_by_cat, initiation_by_cat, actual_by_cat
        ),
        "presale_by_category": _float_map(presale_by_cat),
        "initiation_by_category": _float_map(initiation_by_cat),
        "actual_by_category": _float_map(actual_by_cat),
    }
