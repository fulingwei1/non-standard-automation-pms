# -*- coding: utf-8 -*-
"""三费分摊双口径引擎与差异对照。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_profit_accounting import CommonPeriodExpensePool
from app.services.project_profit_accounting.allocation import summarize_allocations
from app.services.project_profit_accounting.cogs import split_project_costs
from app.services.project_profit_accounting.constants import (
    ALLOWED_ALLOCATION_SCHEMES,
    EXPENSE_CLASS_ADMIN,
    EXPENSE_CLASS_FINANCE,
    EXPENSE_CLASS_SELLING,
    SCHEME_LABELS,
    SCHEME_SIMPLE_REVENUE,
    SCHEME_STANDARD_SCIENTIFIC,
)
from app.services.project_profit_accounting.cutoff import resolve_final_acceptance_cutoff
from app.services.project_profit_accounting.drivers import collect_project_drivers
from app.services.project_profit_accounting.revenue import money, resolve_revenue_ex_tax
from app.services.project_profit_accounting.scheme_config import get_default_scheme
from app.services.project_profit_accounting.warranty import provision_net_impact


ZERO = Decimal("0.00")
POOL_CLASSES = (EXPENSE_CLASS_SELLING, EXPENSE_CLASS_ADMIN, EXPENSE_CLASS_FINANCE)


def _rate(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= 0:
        return ZERO
    return money(numerator * Decimal("100") / denominator)


def upsert_common_pool(
    db: Session,
    *,
    tenant_id: int,
    period: str,
    expense_class: str,
    amount: Decimal,
    description: Optional[str] = None,
    created_by: Optional[int] = None,
) -> CommonPeriodExpensePool:
    expense_class = (expense_class or "").upper()
    if expense_class not in POOL_CLASSES:
        raise ValueError("公共池仅支持 SELLING / ADMIN / FINANCE")
    amount = money(amount)
    if amount < 0:
        raise ValueError("公共池金额不能为负")
    row = (
        db.query(CommonPeriodExpensePool)
        .filter(
            CommonPeriodExpensePool.tenant_id == tenant_id,
            CommonPeriodExpensePool.period == period,
            CommonPeriodExpensePool.expense_class == expense_class,
        )
        .first()
    )
    if row:
        row.amount = amount
        row.description = description
    else:
        row = CommonPeriodExpensePool(
            tenant_id=tenant_id,
            period=period,
            expense_class=expense_class,
            amount=amount,
            description=description,
            created_by=created_by,
        )
        db.add(row)
    db.flush()
    return row


def load_common_pools(
    db: Session, tenant_id: int, period: Optional[str] = None
) -> Dict[str, Decimal]:
    query = db.query(CommonPeriodExpensePool).filter(
        CommonPeriodExpensePool.tenant_id == tenant_id
    )
    if period:
        query = query.filter(CommonPeriodExpensePool.period == period)
    pools = {cls: ZERO for cls in POOL_CLASSES}
    for row in query.all():
        cls = (row.expense_class or "").upper()
        if cls in pools:
            pools[cls] += money(row.amount)
    return pools


def _allocate_by_shares(
    pool_amount: Decimal, shares: List[Tuple[int, float]], project_ids: List[int]
) -> Dict[int, Decimal]:
    """按占比分摊并在末项补差，保证合计守恒。"""
    result = {pid: ZERO for pid in project_ids}
    if pool_amount <= 0 or not project_ids:
        return result
    allocated = ZERO
    for idx, pid in enumerate(project_ids):
        share = Decimal(str(dict(shares).get(pid, 0.0)))
        if idx == len(project_ids) - 1:
            result[pid] = money(pool_amount - allocated)
        else:
            part = money(pool_amount * share)
            result[pid] = part
            allocated += part
    return result


def allocate_common_pools(
    db: Session,
    *,
    tenant_id: int,
    projects: List[Project],
    scheme: str,
    period: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    pools: Optional[Dict[str, Decimal]] = None,
) -> Dict[str, Any]:
    """按指定口径将公共三费池分摊到项目（直归不在此函数内）。"""
    scheme = (scheme or "").upper()
    if scheme not in ALLOWED_ALLOCATION_SCHEMES:
        raise ValueError(f"不支持的分摊口径: {scheme}")

    pools = pools or load_common_pools(db, tenant_id, period)
    drivers = collect_project_drivers(db, projects, start_date, end_date)
    project_ids = [p.id for p in projects]
    driver_map = drivers["projects"]

    revenue_shares = [(pid, driver_map[pid]["revenue_share"]) for pid in project_ids]
    hours_shares = [(pid, driver_map[pid]["hours_share"]) for pid in project_ids]
    capital_shares = [(pid, driver_map[pid]["capital_share"]) for pid in project_ids]

    if scheme == SCHEME_SIMPLE_REVENUE:
        sales_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_SELLING, ZERO), revenue_shares, project_ids
        )
        admin_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_ADMIN, ZERO), revenue_shares, project_ids
        )
        finance_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_FINANCE, ZERO), revenue_shares, project_ids
        )
        methods = {
            EXPENSE_CLASS_SELLING: "REVENUE",
            EXPENSE_CLASS_ADMIN: "REVENUE",
            EXPENSE_CLASS_FINANCE: "REVENUE",
        }
    else:
        sales_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_SELLING, ZERO), revenue_shares, project_ids
        )
        admin_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_ADMIN, ZERO), hours_shares, project_ids
        )
        finance_alloc = _allocate_by_shares(
            pools.get(EXPENSE_CLASS_FINANCE, ZERO), capital_shares, project_ids
        )
        methods = {
            EXPENSE_CLASS_SELLING: "REVENUE",
            EXPENSE_CLASS_ADMIN: "HOURS",
            EXPENSE_CLASS_FINANCE: (
                "REVENUE_FALLBACK"
                if drivers["totals"]["capital_fallback_to_revenue"]
                else "CAPITAL"
            ),
        }

    by_project = {}
    for pid in project_ids:
        sales = sales_alloc[pid]
        admin = admin_alloc[pid]
        finance = finance_alloc[pid]
        by_project[pid] = {
            "sales_allocated": float(sales),
            "admin_allocated": float(admin),
            "finance_allocated": float(finance),
            "total_allocated": float(money(sales + admin + finance)),
            "driver": driver_map.get(pid, {}),
        }

    return {
        "scheme": scheme,
        "scheme_label": SCHEME_LABELS.get(scheme, scheme),
        "methods": methods,
        "pools": {k: float(v) for k, v in pools.items()},
        "drivers_totals": drivers["totals"],
        "by_project": by_project,
    }


def _project_base_profit_components(
    db: Session, project: Project
) -> Dict[str, Decimal]:
    """毛利层与直归费用（不含公共池分摊）。"""
    revenue = resolve_revenue_ex_tax(db, project)
    cutoff, _, _ = resolve_final_acceptance_cutoff(db, project)
    cost_split = split_project_costs(db, project, cutoff=cutoff)
    alloc = summarize_allocations(db, project.id, project.tenant_id)
    provision = provision_net_impact(db, project.id, project.tenant_id)

    revenue_ex_tax = money(revenue.revenue_ex_tax)
    cogs = money(cost_split["cogs_amount"])
    gross = money(revenue_ex_tax - cogs)
    post = money(cost_split["post_acceptance_amount"])
    selling_direct = money(cost_split["selling_expense_amount"]) + money(
        alloc["selling_allocated"]
    )
    admin_direct = money(alloc["by_class"].get(EXPENSE_CLASS_ADMIN, 0))
    finance_direct = money(alloc["by_class"].get(EXPENSE_CLASS_FINANCE, 0))
    # period_allocated in summarize includes ADMIN+RD+FINANCE；RD 仍计入期间费用
    rd_direct = money(alloc["by_class"].get("RD", 0))
    tax = money(alloc["tax_surcharge"])
    warranty = money(provision["net_expense"])
    return {
        "revenue_ex_tax": revenue_ex_tax,
        "cogs": cogs,
        "gross_profit": gross,
        "post_acceptance": post,
        "warranty_net": warranty,
        "selling_direct": selling_direct,
        "admin_direct": admin_direct,
        "finance_direct": finance_direct,
        "rd_direct": rd_direct,
        "tax_surcharge": tax,
    }


def apply_scheme_to_project_profit(
    base: Dict[str, Decimal],
    common: Dict[str, float],
) -> Dict[str, Any]:
    sales = money(base["selling_direct"]) + money(common.get("sales_allocated", 0))
    admin = money(base["admin_direct"]) + money(common.get("admin_allocated", 0))
    finance = money(base["finance_direct"]) + money(common.get("finance_allocated", 0))
    period = admin + finance + money(base["rd_direct"])
    net = money(
        base["gross_profit"]
        - base["post_acceptance"]
        - base["warranty_net"]
        - sales
        - period
        - base["tax_surcharge"]
    )
    return {
        "sales": float(sales),
        "admin": float(admin),
        "finance": float(finance),
        "total_sga": float(money(sales + admin + finance)),
        "period_allocated": float(period),
        "net_profit": float(net),
        "net_margin_rate": float(_rate(net, base["revenue_ex_tax"])),
        "gross_profit": float(base["gross_profit"]),
        "gross_margin_rate": float(_rate(base["gross_profit"], base["revenue_ex_tax"])),
        "revenue_ex_tax": float(base["revenue_ex_tax"]),
    }


def compare_allocation_schemes(
    db: Session,
    *,
    tenant_id: int,
    project_id: Optional[int] = None,
    period: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 200,
) -> Dict[str, Any]:
    """并行计算 STANDARD_SCIENTIFIC 与 SIMPLE_REVENUE，返回差异与驱动因子。"""
    query = db.query(Project).filter(Project.tenant_id == tenant_id)
    if project_id is not None:
        query = query.filter(Project.id == project_id)
    projects = query.order_by(Project.id.asc()).limit(limit).all()
    if not projects:
        return {
            "tenant_id": tenant_id,
            "period": period,
            "default_scheme": get_default_scheme(db, tenant_id),
            "items": [],
            "totals": {},
            "conservation": {},
        }

    pools = load_common_pools(db, tenant_id, period)
    scientific = allocate_common_pools(
        db,
        tenant_id=tenant_id,
        projects=projects,
        scheme=SCHEME_STANDARD_SCIENTIFIC,
        period=period,
        start_date=start_date,
        end_date=end_date,
        pools=pools,
    )
    simple = allocate_common_pools(
        db,
        tenant_id=tenant_id,
        projects=projects,
        scheme=SCHEME_SIMPLE_REVENUE,
        period=period,
        start_date=start_date,
        end_date=end_date,
        pools=pools,
    )

    items = []
    sum_sci = {
        "sales": ZERO,
        "admin": ZERO,
        "finance": ZERO,
        "total": ZERO,
        "net": ZERO,
        "revenue": ZERO,
    }
    sum_simple = {
        "sales": ZERO,
        "admin": ZERO,
        "finance": ZERO,
        "total": ZERO,
        "net": ZERO,
    }

    for project in projects:
        base = _project_base_profit_components(db, project)
        sci_common = scientific["by_project"][project.id]
        simple_common = simple["by_project"][project.id]
        sci_profit = apply_scheme_to_project_profit(base, sci_common)
        simple_profit = apply_scheme_to_project_profit(base, simple_common)

        delta_sales = money(simple_profit["sales"] - sci_profit["sales"])
        delta_admin = money(simple_profit["admin"] - sci_profit["admin"])
        delta_finance = money(simple_profit["finance"] - sci_profit["finance"])
        delta_net = money(simple_profit["net_profit"] - sci_profit["net_profit"])
        delta_margin = money(
            simple_profit["net_margin_rate"] - sci_profit["net_margin_rate"]
        )

        driver = sci_common.get("driver") or {}
        drivers_explain = [
            f"收入占比 {float(driver.get('revenue_share') or 0) * 100:.2f}%",
            f"工时占比 {float(driver.get('hours_share') or 0) * 100:.2f}%",
            f"资金占用占比 {float(driver.get('capital_share') or 0) * 100:.2f}%",
        ]
        if driver.get("capital_share_fallback") == "REVENUE":
            drivers_explain.append(driver.get("capital_share_note") or "资金占用回退收入占比")
        if abs(float(delta_admin)) > 0:
            drivers_explain.append(
                "管理费用：标准版按工时占比，极简版按收入占比 → 产生 delta_admin"
            )
        if abs(float(delta_finance)) > 0:
            drivers_explain.append(
                "财务费用：标准版按资金占用占比，极简版按收入占比 → 产生 delta_finance"
            )
        if abs(float(delta_sales)) < 0.005:
            drivers_explain.append("销售费用：两口径均按收入占比，公共池分摊一致（直归相同）")

        item = {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "revenue_ex_tax": sci_profit["revenue_ex_tax"],
            "STANDARD_SCIENTIFIC": {
                **sci_profit,
                "common_pool": {
                    "sales": sci_common["sales_allocated"],
                    "admin": sci_common["admin_allocated"],
                    "finance": sci_common["finance_allocated"],
                },
            },
            "SIMPLE_REVENUE": {
                **simple_profit,
                "common_pool": {
                    "sales": simple_common["sales_allocated"],
                    "admin": simple_common["admin_allocated"],
                    "finance": simple_common["finance_allocated"],
                },
            },
            "delta": {
                "delta_sales": float(delta_sales),
                "delta_admin": float(delta_admin),
                "delta_finance": float(delta_finance),
                "delta_net_profit": float(delta_net),
                "delta_net_margin": float(delta_margin),
            },
            "drivers": {
                "revenue_share": driver.get("revenue_share"),
                "hours_share": driver.get("hours_share"),
                "capital_share": driver.get("capital_share"),
                "capital_occupation": driver.get("capital"),
                "hours": driver.get("hours"),
                "capital_detail": driver.get("capital_detail"),
                "capital_share_fallback": driver.get("capital_share_fallback"),
                "explanation": drivers_explain,
            },
        }
        items.append(item)

        sum_sci["sales"] += money(sci_profit["sales"])
        sum_sci["admin"] += money(sci_profit["admin"])
        sum_sci["finance"] += money(sci_profit["finance"])
        sum_sci["total"] += money(sci_profit["total_sga"])
        sum_sci["net"] += money(sci_profit["net_profit"])
        sum_sci["revenue"] += money(sci_profit["revenue_ex_tax"])
        sum_simple["sales"] += money(simple_profit["sales"])
        sum_simple["admin"] += money(simple_profit["admin"])
        sum_simple["finance"] += money(simple_profit["finance"])
        sum_simple["total"] += money(simple_profit["total_sga"])
        sum_simple["net"] += money(simple_profit["net_profit"])

    # 公共池分摊守恒：各项目 common_pool 之和 = 池总额
    sci_pool_sum = {
        "sales": money(
            sum(i["STANDARD_SCIENTIFIC"]["common_pool"]["sales"] for i in items)
        ),
        "admin": money(
            sum(i["STANDARD_SCIENTIFIC"]["common_pool"]["admin"] for i in items)
        ),
        "finance": money(
            sum(i["STANDARD_SCIENTIFIC"]["common_pool"]["finance"] for i in items)
        ),
    }
    simple_pool_sum = {
        "sales": money(sum(i["SIMPLE_REVENUE"]["common_pool"]["sales"] for i in items)),
        "admin": money(sum(i["SIMPLE_REVENUE"]["common_pool"]["admin"] for i in items)),
        "finance": money(
            sum(i["SIMPLE_REVENUE"]["common_pool"]["finance"] for i in items)
        ),
    }

    return {
        "tenant_id": tenant_id,
        "period": period,
        "default_scheme": get_default_scheme(db, tenant_id),
        "pools": {k: float(v) for k, v in pools.items()},
        "scheme_meta": {
            SCHEME_STANDARD_SCIENTIFIC: {
                "label": SCHEME_LABELS[SCHEME_STANDARD_SCIENTIFIC],
                "methods": scientific["methods"],
            },
            SCHEME_SIMPLE_REVENUE: {
                "label": SCHEME_LABELS[SCHEME_SIMPLE_REVENUE],
                "methods": simple["methods"],
            },
        },
        "items": items,
        "totals": {
            SCHEME_STANDARD_SCIENTIFIC: {
                "sales": float(sum_sci["sales"]),
                "admin": float(sum_sci["admin"]),
                "finance": float(sum_sci["finance"]),
                "total_sga": float(sum_sci["total"]),
                "net_profit": float(sum_sci["net"]),
                "net_margin_rate": float(_rate(sum_sci["net"], sum_sci["revenue"])),
            },
            SCHEME_SIMPLE_REVENUE: {
                "sales": float(sum_simple["sales"]),
                "admin": float(sum_simple["admin"]),
                "finance": float(sum_simple["finance"]),
                "total_sga": float(sum_simple["total"]),
                "net_profit": float(sum_simple["net"]),
                "net_margin_rate": float(_rate(sum_simple["net"], sum_sci["revenue"])),
            },
            "delta": {
                "delta_sales": float(money(sum_simple["sales"] - sum_sci["sales"])),
                "delta_admin": float(money(sum_simple["admin"] - sum_sci["admin"])),
                "delta_finance": float(
                    money(sum_simple["finance"] - sum_sci["finance"])
                ),
                "delta_net_profit": float(money(sum_simple["net"] - sum_sci["net"])),
            },
        },
        "conservation": {
            "pool_targets": {k: float(v) for k, v in pools.items()},
            "STANDARD_SCIENTIFIC_common_sum": {k: float(v) for k, v in sci_pool_sum.items()},
            "SIMPLE_REVENUE_common_sum": {k: float(v) for k, v in simple_pool_sum.items()},
            "conserved": all(
                abs(float(sci_pool_sum[k] - pools.get(cls, ZERO))) < 0.02
                and abs(float(simple_pool_sum[k] - pools.get(cls, ZERO))) < 0.02
                for k, cls in (
                    ("sales", EXPENSE_CLASS_SELLING),
                    ("admin", EXPENSE_CLASS_ADMIN),
                    ("finance", EXPENSE_CLASS_FINANCE),
                )
            ),
        },
        "drivers_totals": scientific["drivers_totals"],
    }


def export_comparison_csv(comparison: Dict[str, Any]) -> str:
    import csv
    from io import StringIO

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "项目编码",
            "项目名称",
            "不含税收入",
            "标准版-销售",
            "标准版-管理",
            "标准版-财务",
            "标准版-净利润",
            "标准版-净利率%",
            "极简版-销售",
            "极简版-管理",
            "极简版-财务",
            "极简版-净利润",
            "极简版-净利率%",
            "delta_sales",
            "delta_admin",
            "delta_finance",
            "delta_net_profit",
            "delta_net_margin",
            "收入占比",
            "工时占比",
            "资金占用占比",
            "差异动因",
        ]
    )
    for item in comparison.get("items", []):
        sci = item["STANDARD_SCIENTIFIC"]
        simp = item["SIMPLE_REVENUE"]
        delta = item["delta"]
        drivers = item["drivers"]
        writer.writerow(
            [
                item.get("project_code"),
                item.get("project_name"),
                item.get("revenue_ex_tax"),
                sci["sales"],
                sci["admin"],
                sci["finance"],
                sci["net_profit"],
                sci["net_margin_rate"],
                simp["sales"],
                simp["admin"],
                simp["finance"],
                simp["net_profit"],
                simp["net_margin_rate"],
                delta["delta_sales"],
                delta["delta_admin"],
                delta["delta_finance"],
                delta["delta_net_profit"],
                delta["delta_net_margin"],
                drivers.get("revenue_share"),
                drivers.get("hours_share"),
                drivers.get("capital_share"),
                " | ".join(drivers.get("explanation") or []),
            ]
        )
    return buf.getvalue()
