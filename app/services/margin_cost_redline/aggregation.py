# -*- coding: utf-8 -*-
"""只读成本 / 毛利 / EAC 聚合（不写业务台账）。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.project import FinancialProjectCost, Project, ProjectCost
from app.models.purchase import PurchaseOrder
from app.services.cost.cost_basis import (
    actual_project_cost_filter,
    additional_financial_filter,
)
from app.services.cost.ledger_totals import normalized
from app.services.cost.project_margin import contract_bases
from app.services.margin_cost_redline.defaults import (
    ACTIVE_STAGES,
    CATEGORY_BUCKETS,
    SOURCE_BUCKETS,
)
from app.services.payroll_cost.rules import money

ZERO = Decimal("0")

# 采购在途：尚未完全入库但仍占用承诺成本的状态
PURCHASE_IN_TRANSIT_STATUSES = (
    "APPROVED",
    "ORDERED",
    "CONFIRMED",
    "SHIPPED",
    "RECEIVING",
    "PARTIAL_RECEIVED",
)


def _d(value) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value))


def empty_breakdown() -> Dict[str, Decimal]:
    return {
        "material": ZERO,
        "labor": ZERO,
        "outsourcing": ZERO,
        "travel": ZERO,
        "change_rework": ZERO,
        "other": ZERO,
        "total": ZERO,
    }


def breakdown_to_float(parts: Dict[str, Decimal]) -> Dict[str, float]:
    return {k: float(money(v)) for k, v in parts.items()}


def _bucket_for(cost_type: Optional[str], source_type: Optional[str] = None) -> str:
    src = (source_type or "").upper()
    if src in SOURCE_BUCKETS:
        return SOURCE_BUCKETS[src]
    key = normalized(cost_type)
    return CATEGORY_BUCKETS.get(key, "other")


def contract_ex_tax_map(db: Session, projects: List[Project]) -> Dict[int, Decimal]:
    """合同额（不含税）。优先销售合同未税；否则回退项目合同额。"""
    if not projects:
        return {}
    try:
        bases = contract_bases(db, projects)
    except ValueError:
        bases = {}
    result: Dict[int, Decimal] = {}
    for p in projects:
        basis = bases.get(p.id)
        if basis and basis.net is not None and basis.net > 0:
            result[p.id] = _d(basis.net)
        else:
            result[p.id] = _d(p.contract_amount)
    return result


def budget_breakdown_map(
    db: Session, project_ids: List[int]
) -> Dict[int, Dict[str, Decimal]]:
    """按已批准生效预算明细拆解；无明细则空桶。"""
    result = {pid: empty_breakdown() for pid in project_ids}
    if not project_ids:
        return result
    rows = (
        db.query(
            ProjectBudget.project_id,
            ProjectBudgetItem.cost_category,
            ProjectBudgetItem.budget_amount,
        )
        .join(ProjectBudgetItem, ProjectBudgetItem.budget_id == ProjectBudget.id)
        .filter(
            ProjectBudget.project_id.in_(project_ids),
            ProjectBudget.status == "APPROVED",
            ProjectBudget.is_active.is_(True),
        )
        .all()
    )
    for pid, category, amount in rows:
        bucket = _bucket_for(category)
        result[pid][bucket] += _d(amount)
        result[pid]["total"] += _d(amount)
    return result


def actual_breakdown_map(
    db: Session, project_ids: List[int]
) -> Dict[int, Dict[str, Decimal]]:
    """已发生成本拆解：ProjectCost(ACTUAL) + FinancialProjectCost（去重过滤）。"""
    result = {pid: empty_breakdown() for pid in project_ids}
    if not project_ids:
        return result

    cost_rows = (
        db.query(
            ProjectCost.project_id,
            ProjectCost.cost_type,
            ProjectCost.source_type,
            func.sum(ProjectCost.amount),
        )
        .filter(ProjectCost.project_id.in_(project_ids), actual_project_cost_filter())
        .group_by(ProjectCost.project_id, ProjectCost.cost_type, ProjectCost.source_type)
        .all()
    )
    for pid, cost_type, source_type, amount in cost_rows:
        bucket = _bucket_for(cost_type, source_type)
        result[pid][bucket] += _d(amount)
        result[pid]["total"] += _d(amount)

    fin_rows = (
        db.query(
            FinancialProjectCost.project_id,
            FinancialProjectCost.cost_type,
            FinancialProjectCost.source_type,
            func.sum(FinancialProjectCost.amount),
        )
        .filter(
            FinancialProjectCost.project_id.in_(project_ids),
            additional_financial_filter(),
        )
        .group_by(
            FinancialProjectCost.project_id,
            FinancialProjectCost.cost_type,
            FinancialProjectCost.source_type,
        )
        .all()
    )
    for pid, cost_type, source_type, amount in fin_rows:
        bucket = _bucket_for(cost_type, source_type)
        result[pid][bucket] += _d(amount)
        result[pid]["total"] += _d(amount)

    return result


def purchase_in_transit_map(
    db: Session, project_ids: List[int]
) -> Dict[int, Decimal]:
    """采购在途承诺额（未完全入库订单总额）。已入账到 ProjectCost 的部分仍保留在实际成本。"""
    result = {pid: ZERO for pid in project_ids}
    if not project_ids:
        return result
    rows = (
        db.query(PurchaseOrder.project_id, func.sum(PurchaseOrder.total_amount))
        .filter(
            PurchaseOrder.project_id.in_(project_ids),
            PurchaseOrder.status.in_(PURCHASE_IN_TRANSIT_STATUSES),
        )
        .group_by(PurchaseOrder.project_id)
        .all()
    )
    for pid, amount in rows:
        result[pid] = _d(amount)
    return result


def compute_eac(
    actual: Decimal,
    budget: Decimal,
    progress_pct: Decimal,
) -> Decimal:
    """EAC = 已发生 + 剩余预算；若进度>0 且消耗快于进度，按进度外推取较大值。"""
    remaining = max(budget - actual, ZERO) if budget > 0 else ZERO
    eac_budget = actual + remaining
    if progress_pct and progress_pct > 0:
        eac_progress = actual / (progress_pct / Decimal("100"))
        return max(eac_budget, eac_progress)
    return eac_budget if budget > 0 else actual


def margin_rate(revenue: Decimal, cost: Decimal) -> Optional[Decimal]:
    if revenue is None or revenue <= 0:
        return None
    return (revenue - cost) * Decimal("100") / revenue


def forecast_breakdown(
    budget_parts: Dict[str, Decimal],
    actual_parts: Dict[str, Decimal],
    eac: Decimal,
) -> Dict[str, Decimal]:
    """预测完工结构：按预算比例分摊 EAC，若预算为空则用实际比例。"""
    base = budget_parts if budget_parts.get("total", ZERO) > 0 else actual_parts
    total_base = base.get("total", ZERO)
    result = empty_breakdown()
    if eac <= 0:
        return result
    if total_base <= 0:
        result["other"] = eac
        result["total"] = eac
        return result
    keys = ("material", "labor", "outsourcing", "travel", "change_rework", "other")
    allocated = ZERO
    for key in keys:
        share = base.get(key, ZERO) / total_base
        value = money(eac * share)
        result[key] = value
        allocated += value
    # 分位差补到 other
    result["other"] = money(result["other"] + (eac - allocated))
    result["total"] = money(eac)
    return result


def list_active_projects(db: Session, tenant_id: int, project_ids=None) -> List[Project]:
    query = db.query(Project).filter(
        Project.tenant_id == tenant_id,
        Project.is_active.is_(True),
        Project.stage.in_(ACTIVE_STAGES),
    )
    if project_ids is not None:
        query = query.filter(Project.id.in_(list(project_ids)))
    return query.order_by(Project.id.desc()).all()


def aggregate_projects(
    db: Session, projects: List[Project]
) -> Dict[int, Dict[str, Any]]:
    """批量聚合项目毛利 / EAC / 成本结构。"""
    if not projects:
        return {}
    pids = [p.id for p in projects]
    contracts = contract_ex_tax_map(db, projects)
    budgets = budget_breakdown_map(db, pids)
    actuals = actual_breakdown_map(db, pids)
    in_transit = purchase_in_transit_map(db, pids)

    out: Dict[int, Dict[str, Any]] = {}
    for p in projects:
        budget_parts = budgets[p.id]
        actual_parts = actuals[p.id]
        # 预算总额：明细优先，否则用项目主档
        budget_total = budget_parts["total"]
        if budget_total <= 0:
            budget_total = _d(p.budget_amount)
            budget_parts = dict(budget_parts)
            budget_parts["total"] = budget_total
            if budget_total > 0 and budget_parts["other"] == ZERO:
                budget_parts["other"] = budget_total

        # 物料：实际 + 在途（在途仅补充未入账承诺，避免重复：取 max(actual_material, in_transit)）
        material_actual = actual_parts["material"]
        transit = in_transit.get(p.id, ZERO)
        material_committed = max(material_actual, transit)
        # 将在途超出部分并入实际物料口径展示
        display_actual = dict(actual_parts)
        extra_transit = max(transit - material_actual, ZERO)
        if extra_transit > 0:
            display_actual["material"] = material_committed
            display_actual["total"] = actual_parts["total"] + extra_transit

        actual_total = display_actual["total"]
        progress = _d(p.progress_pct)
        eac = compute_eac(actual_total, budget_total, progress)
        contract = contracts.get(p.id, ZERO)
        current_m = margin_rate(contract, actual_total)
        forecast_m = margin_rate(contract, eac)
        burn = (
            (actual_total / budget_total * Decimal("100"))
            if budget_total > 0
            else None
        )
        forecast_parts = forecast_breakdown(budget_parts, display_actual, eac)

        out[p.id] = {
            "project": p,
            "contract_amount_ex_tax": money(contract),
            "budget_cost": money(budget_total),
            "actual_cost": money(actual_total),
            "eac_cost": money(eac),
            "budget_burn_pct": float(money(burn)) if burn is not None else None,
            "current_margin_rate": float(money(current_m)) if current_m is not None else None,
            "forecast_margin_rate": float(money(forecast_m)) if forecast_m is not None else None,
            "progress_pct": float(progress),
            "budget_breakdown": budget_parts,
            "actual_breakdown": display_actual,
            "forecast_breakdown": forecast_parts,
            "purchase_in_transit": money(transit),
        }
    return out


def detect_overrun_sources(
    budget_parts: Dict[str, Decimal],
    actual_parts: Dict[str, Decimal],
) -> Dict[str, Any]:
    """识别三大超支源头：物料、工时、变更/返工。"""
    sources = {}
    for key, label in (
        ("material", "物料超预算"),
        ("labor", "工时超预算"),
        ("change_rework", "变更/返工吞噬毛利"),
    ):
        budget = budget_parts.get(key, ZERO)
        actual = actual_parts.get(key, ZERO)
        overrun = actual - budget if budget > 0 else (actual if actual > 0 and key == "change_rework" else ZERO)
        if overrun > 0 or (key == "change_rework" and actual > 0):
            sources[key] = {
                "label": label,
                "budget": float(money(budget)),
                "actual": float(money(actual)),
                "overrun": float(money(max(overrun, ZERO) if key != "change_rework" else actual)),
                "triggered": True,
            }
        else:
            sources[key] = {
                "label": label,
                "budget": float(money(budget)),
                "actual": float(money(actual)),
                "overrun": 0.0,
                "triggered": False,
            }
    return sources
