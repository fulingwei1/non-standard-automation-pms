# -*- coding: utf-8 -*-
"""统一项目毛利润 / 净利润口径。"""

import json
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_profit_accounting import ProjectProfitSnapshot
from app.services.project_profit_accounting.allocation import (
    list_allocations,
    summarize_allocations,
)
from app.services.project_profit_accounting.cogs import split_project_costs
from app.services.project_profit_accounting.cutoff import resolve_final_acceptance_cutoff
from app.services.project_profit_accounting.revenue import (
    money,
    resolve_revenue_ex_tax,
    revenue_dict,
)
from app.services.project_profit_accounting.warranty import (
    list_ledger,
    provision_net_impact,
)


ZERO = Decimal("0.00")


def _rate(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= 0:
        return ZERO
    return money(numerator * Decimal("100") / denominator)


def calculate_project_profit(
    db: Session,
    project_id: int,
    tenant_id: Optional[int] = None,
    allocation_scheme: Optional[str] = None,
    allocation_period: Optional[str] = None,
) -> Dict[str, Any]:
    """
    项目毛利润 = 不含税确认收入 − 终验前主营业务成本（COGS）
    项目净利润 = 毛利润 − 终验后售后/质保费用 − 预计负债净计提
                 − 销售费用 − 分摊期间费用 − 税金及附加

    allocation_scheme 可切换 STANDARD_SCIENTIFIC / SIMPLE_REVENUE；
    为空时使用租户年度默认口径。
    """
    from app.services.project_profit_accounting.constants import (
        EXPENSE_CLASS_ADMIN,
        EXPENSE_CLASS_FINANCE,
        SCHEME_LABELS,
    )
    from app.services.project_profit_accounting.dual_allocation import (
        allocate_common_pools,
    )
    from app.services.project_profit_accounting.scheme_config import get_default_scheme

    query = db.query(Project).filter(Project.id == project_id)
    if tenant_id is not None:
        query = query.filter(Project.tenant_id == tenant_id)
    project = query.first()
    if not project:
        return {"error": "项目不存在"}

    revenue = resolve_revenue_ex_tax(db, project)
    cutoff, acceptance_id, cutoff_source = resolve_final_acceptance_cutoff(db, project)
    cost_split = split_project_costs(db, project, cutoff=cutoff)
    alloc = summarize_allocations(db, project.id, project.tenant_id)
    provision = provision_net_impact(db, project.id, project.tenant_id)

    scheme = allocation_scheme
    if not scheme and project.tenant_id is not None:
        scheme = get_default_scheme(db, project.tenant_id)
    common_sales = ZERO
    common_admin = ZERO
    common_finance = ZERO
    scheme_methods = {}
    if scheme and project.tenant_id is not None:
        peer_projects = (
            db.query(Project).filter(Project.tenant_id == project.tenant_id).all()
        )
        common = allocate_common_pools(
            db,
            tenant_id=project.tenant_id,
            projects=peer_projects,
            scheme=scheme,
            period=allocation_period,
        )
        mine = common["by_project"].get(project.id, {})
        common_sales = money(mine.get("sales_allocated", 0))
        common_admin = money(mine.get("admin_allocated", 0))
        common_finance = money(mine.get("finance_allocated", 0))
        scheme_methods = common.get("methods") or {}

    revenue_ex_tax = money(revenue.revenue_ex_tax)
    cogs = money(cost_split["cogs_amount"])
    post_acceptance = money(cost_split["post_acceptance_amount"])
    selling_from_costs = money(cost_split["selling_expense_amount"])
    selling_allocated = money(alloc["selling_allocated"]) + common_sales
    selling_total = selling_from_costs + selling_allocated
    # 直归 ADMIN/RD/FINANCE + 公共池 ADMIN/FINANCE
    period_allocated = (
        money(alloc["period_allocated"]) + common_admin + common_finance
    )
    tax_surcharge = money(alloc["tax_surcharge"])
    warranty_net = money(provision["net_expense"])

    gross_profit = money(revenue_ex_tax - cogs)
    gross_margin_rate = _rate(gross_profit, revenue_ex_tax)

    net_profit = money(
        gross_profit
        - post_acceptance
        - warranty_net
        - selling_total
        - period_allocated
        - tax_surcharge
    )
    net_margin_rate = _rate(net_profit, revenue_ex_tax)

    waterfall = [
        {"label": "不含税确认收入", "amount": float(revenue_ex_tax), "sign": "+"},
        {"label": "主营业务成本(COGS)", "amount": float(cogs), "sign": "-"},
        {"label": "项目毛利润", "amount": float(gross_profit), "sign": "="},
        {
            "label": "终验后售后/质保费用",
            "amount": float(post_acceptance),
            "sign": "-",
        },
        {
            "label": "预计负债净计提(产品质量保证)",
            "amount": float(warranty_net),
            "sign": "-",
        },
        {"label": "销售费用", "amount": float(selling_total), "sign": "-"},
        {"label": "分摊期间费用", "amount": float(period_allocated), "sign": "-"},
        {"label": "税金及附加", "amount": float(tax_surcharge), "sign": "-"},
        {"label": "项目净利润", "amount": float(net_profit), "sign": "="},
    ]

    return {
        "project_id": project.id,
        "project_code": project.project_code,
        "project_name": project.project_name,
        "tenant_id": project.tenant_id,
        "revenue": revenue_dict(revenue),
        "revenue_ex_tax": float(revenue_ex_tax),
        "revenue_basis": revenue.revenue_basis,
        "tax_rate": float(revenue.tax_rate),
        "final_acceptance_cutoff_date": cutoff.isoformat() if cutoff else None,
        "cutoff_source": cutoff_source,
        "acceptance_order_id": acceptance_id,
        "cogs_amount": float(cogs),
        "gross_profit": float(gross_profit),
        "gross_margin_rate": float(gross_margin_rate),
        "post_acceptance_expense": float(post_acceptance),
        "warranty_provision": {
            "accrual": float(provision["accrual"]),
            "utilize": float(provision["utilize"]),
            "reverse": float(provision["reverse"]),
            "balance": float(provision["balance"]),
            "net_expense": float(warranty_net),
        },
        "selling_expense": float(selling_total),
        "selling_expense_detail": {
            "from_financial_costs": float(selling_from_costs),
            "from_direct_allocations": float(alloc["selling_allocated"]),
            "from_common_pool": float(common_sales),
            "from_allocations": float(selling_allocated),
        },
        "allocated_period_expense": float(period_allocated),
        "allocated_by_class": {
            **alloc["by_class"],
            EXPENSE_CLASS_ADMIN: float(
                money(alloc["by_class"].get(EXPENSE_CLASS_ADMIN, 0)) + common_admin
            ),
            EXPENSE_CLASS_FINANCE: float(
                money(alloc["by_class"].get(EXPENSE_CLASS_FINANCE, 0)) + common_finance
            ),
        },
        "common_pool_allocation": {
            "sales": float(common_sales),
            "admin": float(common_admin),
            "finance": float(common_finance),
        },
        "allocation_scheme": scheme,
        "allocation_scheme_label": SCHEME_LABELS.get(scheme or "", scheme),
        "allocation_methods": scheme_methods,
        "tax_surcharge": float(tax_surcharge),
        "net_profit": float(net_profit),
        "net_margin_rate": float(net_margin_rate),
        "waterfall": waterfall,
        "cost_split": {
            "cogs_items": cost_split["cogs_items"],
            "post_acceptance_items": cost_split["post_acceptance_items"],
            "selling_items": cost_split["selling_items"],
        },
        "allocations": list_allocations(db, project.id, project.tenant_id),
        "warranty_ledger": list_ledger(db, project.id, project.tenant_id),
    }


def calculate_gross_margin(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> Dict[str, Any]:
    result = calculate_project_profit(db, project_id, tenant_id)
    if result.get("error"):
        return result
    return {
        "project_id": result["project_id"],
        "revenue_ex_tax": result["revenue_ex_tax"],
        "revenue_basis": result["revenue_basis"],
        "tax_rate": result["tax_rate"],
        "cogs_amount": result["cogs_amount"],
        "gross_profit": result["gross_profit"],
        "gross_margin_rate": result["gross_margin_rate"],
        "final_acceptance_cutoff_date": result["final_acceptance_cutoff_date"],
    }


def calculate_net_margin(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> Dict[str, Any]:
    result = calculate_project_profit(db, project_id, tenant_id)
    if result.get("error"):
        return result
    return {
        "project_id": result["project_id"],
        "revenue_ex_tax": result["revenue_ex_tax"],
        "net_profit": result["net_profit"],
        "net_margin_rate": result["net_margin_rate"],
        "gross_profit": result["gross_profit"],
        "gross_margin_rate": result["gross_margin_rate"],
    }


def batch_project_profits(
    db: Session,
    tenant_id: int,
    project_ids: Optional[List[int]] = None,
    limit: int = 100,
    allocation_scheme: Optional[str] = None,
    allocation_period: Optional[str] = None,
) -> Dict[str, Any]:
    query = db.query(Project).filter(Project.tenant_id == tenant_id)
    if project_ids:
        query = query.filter(Project.id.in_(project_ids))
    projects = query.order_by(Project.id.desc()).limit(limit).all()
    items = []
    total_revenue = ZERO
    total_cogs = ZERO
    total_gross = ZERO
    total_net = ZERO
    for project in projects:
        row = calculate_project_profit(
            db,
            project.id,
            tenant_id,
            allocation_scheme=allocation_scheme,
            allocation_period=allocation_period,
        )
        if row.get("error"):
            continue
        items.append(
            {
                "project_id": row["project_id"],
                "project_code": row["project_code"],
                "project_name": row["project_name"],
                "revenue_ex_tax": row["revenue_ex_tax"],
                "revenue_basis": row["revenue_basis"],
                "tax_rate": row["tax_rate"],
                "cogs_amount": row["cogs_amount"],
                "gross_profit": row["gross_profit"],
                "gross_margin_rate": row["gross_margin_rate"],
                "post_acceptance_expense": row["post_acceptance_expense"],
                "net_profit": row["net_profit"],
                "net_margin_rate": row["net_margin_rate"],
                "allocation_scheme": row.get("allocation_scheme"),
                "final_acceptance_cutoff_date": row["final_acceptance_cutoff_date"],
            }
        )
        total_revenue += money(row["revenue_ex_tax"])
        total_cogs += money(row["cogs_amount"])
        total_gross += money(row["gross_profit"])
        total_net += money(row["net_profit"])

    return {
        "tenant_id": tenant_id,
        "count": len(items),
        "items": items,
        "totals": {
            "revenue_ex_tax": float(total_revenue),
            "cogs_amount": float(total_cogs),
            "gross_profit": float(total_gross),
            "gross_margin_rate": float(_rate(total_gross, total_revenue)),
            "net_profit": float(total_net),
            "net_margin_rate": float(_rate(total_net, total_revenue)),
        },
    }


def company_financial_metrics(
    db: Session,
    tenant_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[str, Any]:
    """管理节律等聚合入口：返回统一毛利率与净利率（不再互相等同）。"""
    query = db.query(Project)
    if tenant_id is not None:
        query = query.filter(Project.tenant_id == tenant_id)
    projects = query.all()
    total_revenue = ZERO
    total_cogs = ZERO
    total_gross = ZERO
    total_net = ZERO
    for project in projects:
        row = calculate_project_profit(db, project.id, project.tenant_id)
        if row.get("error"):
            continue
        # 可选：按快照/终验日过滤；无日期时纳入全部
        cutoff = row.get("final_acceptance_cutoff_date")
        if start_date or end_date:
            if not cutoff:
                continue
            d = date.fromisoformat(cutoff)
            if start_date and d < start_date:
                continue
            if end_date and d > end_date:
                continue
        total_revenue += money(row["revenue_ex_tax"])
        total_cogs += money(row["cogs_amount"])
        total_gross += money(row["gross_profit"])
        total_net += money(row["net_profit"])

    return {
        "revenue": float(total_revenue),
        "cost": float(total_cogs),
        "profit": float(total_gross),
        "gross_margin_rate": float(_rate(total_gross, total_revenue)),
        "net_profit": float(total_net),
        "net_profit_rate": float(_rate(total_net, total_revenue)),
        "cash_flow": float(total_net),
    }


def save_snapshot(
    db: Session,
    project_id: int,
    tenant_id: Optional[int] = None,
    created_by: Optional[int] = None,
) -> Dict[str, Any]:
    result = calculate_project_profit(db, project_id, tenant_id)
    if result.get("error"):
        return result
    if result.get("tenant_id") is None:
        return {"error": "项目缺少租户"}
    snapshot = ProjectProfitSnapshot(
        tenant_id=result["tenant_id"],
        project_id=project_id,
        snapshot_date=date.today(),
        revenue_ex_tax=money(result["revenue_ex_tax"]),
        revenue_basis=result["revenue_basis"],
        tax_rate=money(result["tax_rate"]),
        cutoff_date=(
            date.fromisoformat(result["final_acceptance_cutoff_date"])
            if result["final_acceptance_cutoff_date"]
            else None
        ),
        cogs_amount=money(result["cogs_amount"]),
        gross_profit=money(result["gross_profit"]),
        gross_margin_rate=money(result["gross_margin_rate"]),
        post_acceptance_expense=money(result["post_acceptance_expense"]),
        warranty_provision_net=money(result["warranty_provision"]["net_expense"]),
        selling_expense=money(result["selling_expense"]),
        allocated_period_expense=money(result["allocated_period_expense"]),
        tax_surcharge=money(result["tax_surcharge"]),
        net_profit=money(result["net_profit"]),
        net_margin_rate=money(result["net_margin_rate"]),
        detail_json=json.dumps(result["waterfall"], ensure_ascii=False),
        created_by=created_by,
    )
    db.add(snapshot)
    db.flush()
    return {"snapshot_id": snapshot.id, **{k: result[k] for k in (
        "project_id",
        "revenue_ex_tax",
        "gross_profit",
        "gross_margin_rate",
        "net_profit",
        "net_margin_rate",
    )}}
