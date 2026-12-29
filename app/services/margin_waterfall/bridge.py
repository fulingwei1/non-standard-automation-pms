# -*- coding: utf-8 -*-
"""单项目毛利瀑布穿透引擎（6 段桥接 + 终验后费用独立列示）。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.project import Project
from app.services.margin_waterfall.constants import (
    ALLOCATION_SIMPLE,
    ALLOCATION_STANDARD,
    ALLOWED_ALLOCATION_SCHEMES,
    BRIDGE_ACTUAL_MARGIN,
    BRIDGE_AFTER_SALES,
    BRIDGE_ECN_VO,
    BRIDGE_LABOR_TRAVEL,
    BRIDGE_PRESALE_GAP,
    BRIDGE_SIGNED_BASELINE,
    BRIDGE_SUPPLY_CHAIN,
    ECN_SCRAP_TYPES,
    LABOR_TRAVEL_CATEGORIES,
    LEAK_KEYS,
    LEAK_LABELS,
    SUPPLY_CATEGORIES,
)
from app.services.presale_budget_baseline.compare import build_three_way_compare
from app.services.project_profit_accounting.constants import SCHEME_LABELS
from app.services.project_profit_accounting.dual_allocation import (
    _project_base_profit_components,
    allocate_common_pools,
    apply_scheme_to_project_profit,
)
from app.services.project_profit_accounting.revenue import money


ZERO = Decimal("0.00")


def _rate(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= 0:
        return ZERO
    return money(numerator * Decimal("100") / denominator)


def _sum_cats(by_cat: Dict[str, Any], keys: Tuple[str, ...]) -> Decimal:
    total = ZERO
    for key in keys:
        total += money(by_cat.get(key, 0))
    return money(total)


def _vo_net_revenue(db: Session, project_id: int, tenant_id: Optional[int]) -> Decimal:
    """已签字 VO 的合同增补收入（不含税近似：优先回写差额，否则建议金额）。"""
    try:
        from app.models.ecn_variation_order import (
            VO_CUSTOMER_SIGNED,
            EcnVariationOrder,
        )
    except Exception:
        return ZERO

    query = db.query(EcnVariationOrder).filter(
        EcnVariationOrder.project_id == project_id,
        EcnVariationOrder.status == VO_CUSTOMER_SIGNED,
    )
    if tenant_id is not None:
        query = query.filter(
            (EcnVariationOrder.tenant_id == tenant_id)
            | (EcnVariationOrder.tenant_id.is_(None))
        )
    total = ZERO
    for vo in query.all():
        before = money(getattr(vo, "contract_amount_before", 0) or 0)
        after = money(getattr(vo, "contract_amount_after", 0) or 0)
        if after > before > 0:
            total += money(after - before)
        else:
            total += money(getattr(vo, "suggested_vo_amount", 0) or 0)
    return money(total)


def _ecn_cogs_costs(
    db: Session, project_id: int, tenant_id: Optional[int]
) -> Tuple[Decimal, Decimal, Dict[str, float]]:
    """
    ECN 返工/呆滞等成本（仅 PROJECT_COGS / 未标记桶，排除 AFTER_SALES）。
    返回 (ecn_total, scrap_rework_portion, by_type)。
    """
    try:
        from app.modules.ecn.models.cost_record import EcnCostRecord
        from app.modules.ecn.models.core import Ecn
    except Exception:
        return ZERO, ZERO, {}

    ecn_ids = [
        row.id
        for row in db.query(Ecn.id).filter(Ecn.project_id == project_id).all()
    ]
    if not ecn_ids:
        return ZERO, ZERO, {}

    records = (
        db.query(EcnCostRecord)
        .filter(EcnCostRecord.ecn_id.in_(ecn_ids))
        .all()
    )
    total = ZERO
    scrap = ZERO
    by_type: Dict[str, Decimal] = {}
    for rec in records:
        bucket = (getattr(rec, "cost_bucket", None) or "PROJECT_COGS").upper()
        if bucket in ("AFTER_SALES_EXPENSE", "AFTER_SALES", "PERIOD_EXPENSE"):
            continue
        amt = money(
            getattr(rec, "actual_amount", None)
            or getattr(rec, "estimated_amount", None)
            or 0
        )
        ctype = (getattr(rec, "cost_type", None) or "OTHER").upper()
        total += amt
        by_type[ctype] = by_type.get(ctype, ZERO) + amt
        if ctype in ECN_SCRAP_TYPES:
            scrap += amt
    return (
        money(total),
        money(scrap),
        {k: float(v) for k, v in by_type.items()},
    )


def _module_reuse_rate(db: Session, project: Project) -> Optional[float]:
    """尽量复用标准模块选型基线复用率；缺失时返回 None。"""
    try:
        from app.models.standard_module import ModuleSelectionBaseline

        row = (
            db.query(ModuleSelectionBaseline)
            .filter(
                ModuleSelectionBaseline.tenant_id == project.tenant_id,
                ModuleSelectionBaseline.project_id == project.id,
                ModuleSelectionBaseline.status == "ACTIVE",
                ModuleSelectionBaseline.tenant_id == project.tenant_id,
            )
            .order_by(ModuleSelectionBaseline.id.desc())
            .first()
        )
        if not row:
            return None
        rate = getattr(row, "reuse_rate_amount", None)
        if rate is None:
            rate = getattr(row, "reuse_rate_station", None)
        if rate is None:
            return None
        return float(money(rate))
    except Exception:
        return None


def _after_sales_expense(
    db: Session, project: Project, post_from_split: Decimal
) -> Tuple[Decimal, List[Dict[str, Any]]]:
    """终验后售后期间费用：COGS 切分 + AfterSalesCostEntry，绝不进毛利。"""
    items: List[Dict[str, Any]] = []
    total = money(post_from_split)
    if post_from_split > 0:
        items.append(
            {
                "source": "POST_ACCEPTANCE_SPLIT",
                "label": "终验后成本切分",
                "amount": float(post_from_split),
                "accounting": "AFTER_SALES_EXPENSE",
                "in_cogs": False,
                "reduces_gross_margin": False,
            }
        )
    try:
        from app.models.after_sales import AfterSalesCostEntry

        query = db.query(AfterSalesCostEntry).filter(
            AfterSalesCostEntry.project_id == project.id
        )
        if project.tenant_id is not None:
            query = query.filter(AfterSalesCostEntry.tenant_id == project.tenant_id)
        for row in query.all():
            category = (
                getattr(row, "expense_category", None)
                or getattr(row, "entry_type", None)
                or ""
            ).upper()
            if category in ("AFTER_SALES_REVENUE",):
                continue
            amt = money(getattr(row, "amount", 0) or 0)
            # 已在 split 中计入的跳过重复；此处补充独立售后台账
            if amt <= 0:
                continue
            items.append(
                {
                    "source": "AFTER_SALES_COST_ENTRY",
                    "label": category or "AFTER_SALES_EXPENSE",
                    "amount": float(amt),
                    "accounting": "AFTER_SALES_EXPENSE",
                    "in_cogs": False,
                    "reduces_gross_margin": False,
                    "entry_id": getattr(row, "id", None),
                }
            )
            # 若 split 已含，不重复累加金额；仅当 split 为 0 时用台账合计
            if post_from_split <= 0:
                total += amt
    except Exception:
        pass
    return money(total), items


def _dual_net_contribution(
    db: Session,
    project: Project,
    *,
    preferred_scheme: Optional[str],
) -> Dict[str, Any]:
    """
    三费分摊后税前项目净贡献双口径对比。
    硬规则：终验后费用不扣减毛利；净贡献对比仅体现三费口径差。
    """
    tenant_id = project.tenant_id
    if tenant_id is None:
        return {
            "standard_scientific": None,
            "simple_revenue": None,
            "delta": None,
            "note": "缺少租户，无法分摊三费",
        }

    peers = db.query(Project).filter(Project.tenant_id == tenant_id).all()
    base = _project_base_profit_components(db, project)
    # 净贡献不扣终验后费用（与毛利硬边界一致；售后单独卡片）
    base_for_contrib = dict(base)
    base_for_contrib["post_acceptance"] = ZERO
    base_for_contrib["warranty_net"] = ZERO

    sci_alloc = allocate_common_pools(
        db,
        tenant_id=tenant_id,
        projects=peers,
        scheme=ALLOCATION_STANDARD,
    )
    simple_alloc = allocate_common_pools(
        db,
        tenant_id=tenant_id,
        projects=peers,
        scheme=ALLOCATION_SIMPLE,
    )
    sci = apply_scheme_to_project_profit(
        base_for_contrib, sci_alloc["by_project"].get(project.id, {})
    )
    simple = apply_scheme_to_project_profit(
        base_for_contrib, simple_alloc["by_project"].get(project.id, {})
    )
    preferred = preferred_scheme if preferred_scheme in ALLOWED_ALLOCATION_SCHEMES else ALLOCATION_STANDARD
    return {
        "preferred_scheme": preferred,
        "preferred_label": SCHEME_LABELS.get(preferred, preferred),
        "standard_scientific": {
            **sci,
            "scheme": ALLOCATION_STANDARD,
            "label": SCHEME_LABELS[ALLOCATION_STANDARD],
        },
        "simple_revenue": {
            **simple,
            "scheme": ALLOCATION_SIMPLE,
            "label": SCHEME_LABELS[ALLOCATION_SIMPLE],
        },
        "delta": {
            "net_profit": float(
                money(simple["net_profit"] - sci["net_profit"])
            ),
            "net_margin_rate": float(
                money(simple["net_margin_rate"] - sci["net_margin_rate"])
            ),
            "sales": float(money(simple["sales"] - sci["sales"])),
            "admin": float(money(simple["admin"] - sci["admin"])),
            "finance": float(money(simple["finance"] - sci["finance"])),
        },
        "note": (
            "税前项目净贡献 = 终验毛利 − 三费分摊 − 税金；"
            "终验后售后期间费用独立列示，不扣减毛利与净贡献"
        ),
    }


def build_margin_waterfall(
    db: Session,
    project_id: int,
    *,
    tenant_id: Optional[int] = None,
    allocation_scheme: Optional[str] = None,
) -> Dict[str, Any]:
    """
    构建单项目毛利瀑布穿透。

    桥接：
    1. 签约基准毛利
    2. 售前估价/漏项偏差
    3. ECN/VO 净影响
    4. 供应链价差与外协报废
    5. 研发/调试工时差旅超支
    6. 实际终验毛利
    7. 独立：终验后售后期间费用（不进 COGS / 不扣毛利）
    """
    query = db.query(Project).filter(Project.id == project_id)
    if tenant_id is not None:
        query = query.filter(Project.tenant_id == tenant_id)
    project = query.first()
    if not project:
        return {"error": "项目不存在或不属于当前公司"}

    compare = build_three_way_compare(db, project, tenant_id=tenant_id)
    from app.services.project_profit_accounting.revenue import resolve_revenue_ex_tax

    revenue = resolve_revenue_ex_tax(db, project)
    revenue_ex_tax = money(revenue.revenue_ex_tax)

    presale = money(compare.get("presale_estimate") or 0)
    initiation = money(compare.get("initiation_budget") or 0)
    if initiation <= 0:
        initiation = presale
    actual_cogs = money(compare.get("actual_cost") or 0)
    post_from_split = money(compare.get("post_acceptance_expense") or 0)

    presale_by = compare.get("presale_by_category") or {}
    initiation_by = compare.get("initiation_by_category") or {}
    actual_by = compare.get("actual_by_category") or {}

    # 预算侧优先立项基线
    budget_by = initiation_by if money(sum(money(v) for v in initiation_by.values())) > 0 else presale_by
    budget_supply = _sum_cats(budget_by, SUPPLY_CATEGORIES)
    budget_labor = _sum_cats(budget_by, LABOR_TRAVEL_CATEGORIES)
    actual_supply = _sum_cats(actual_by, SUPPLY_CATEGORIES)
    actual_labor = _sum_cats(actual_by, LABOR_TRAVEL_CATEGORIES)

    vo_revenue = _vo_net_revenue(db, project.id, project.tenant_id)
    ecn_total, ecn_scrap, ecn_by_type = _ecn_cogs_costs(
        db, project.id, project.tenant_id
    )

    # 1) 签约基准毛利：合同不含税 − 售前预算基线
    signed_margin = money(revenue_ex_tax - presale)
    signed_rate = _rate(signed_margin, revenue_ex_tax)

    # 2) 售前漏项：立项/设计预算相对售前的净偏差（成本升高 → 毛利减少，金额为负）
    presale_gap = money(presale - initiation)

    # 3) ECN/VO：增补收入 − ECN 返工呆滞成本
    ecn_vo_net = money(vo_revenue - ecn_total)

    # 4) 供应链：预算供应链 − 实际供应链；报废损耗已在 ECN 中时避免双计，
    #    价差用「实际供应链 − 预算」扣减；ECN scrap 若已含在 actual_cogs 中则不另加。
    #    口径：供应链漏损 = −(actual_supply − budget_supply)，但剔除已计入 ECN 的 scrap 部分
    #    以避免与桥接 3 重复：若 ecn_scrap > 0，供应链仅计价差净额。
    supply_raw = money(budget_supply - actual_supply)
    # 若 ECN scrap 已体现在 actual_supply，从供应链段中加回 scrap 以免与 ECN 段双计
    supply_variance = money(supply_raw + min(ecn_scrap, max(ZERO, actual_supply - budget_supply)))

    # 5) 工时差旅超支
    labor_variance = money(budget_labor - actual_labor)

    # 实际终验毛利（硬规则：不含终验后费用）
    actual_margin = money(revenue_ex_tax - actual_cogs)
    actual_rate = _rate(actual_margin, revenue_ex_tax)

    # 残差：保证桥接可对账
    bridged = money(
        signed_margin + presale_gap + ecn_vo_net + supply_variance + labor_variance
    )
    residual = money(actual_margin - bridged)

    after_sales_total, after_sales_items = _after_sales_expense(
        db, project, post_from_split
    )

    dual = _dual_net_contribution(
        db, project, preferred_scheme=allocation_scheme
    )

    bridges = [
        {
            "code": BRIDGE_SIGNED_BASELINE,
            "label": "签约基准毛利",
            "amount": float(signed_margin),
            "sign": "=",
            "detail": {
                "revenue_ex_tax": float(revenue_ex_tax),
                "presale_baseline_cost": float(presale),
                "margin_rate": float(signed_rate),
            },
        },
        {
            "code": BRIDGE_PRESALE_GAP,
            "label": LEAK_LABELS[BRIDGE_PRESALE_GAP],
            "amount": float(presale_gap),
            "sign": "+/-",
            "detail": {
                "presale_estimate": float(presale),
                "initiation_budget": float(initiation),
                "gap_cost": float(money(initiation - presale)),
            },
        },
        {
            "code": BRIDGE_ECN_VO,
            "label": LEAK_LABELS[BRIDGE_ECN_VO],
            "amount": float(ecn_vo_net),
            "sign": "+/-",
            "detail": {
                "vo_supplemental_revenue": float(vo_revenue),
                "ecn_rework_scrap_cost": float(ecn_total),
                "ecn_by_type": ecn_by_type,
            },
        },
        {
            "code": BRIDGE_SUPPLY_CHAIN,
            "label": LEAK_LABELS[BRIDGE_SUPPLY_CHAIN],
            "amount": float(supply_variance),
            "sign": "+/-",
            "detail": {
                "budget_supply": float(budget_supply),
                "actual_supply": float(actual_supply),
                "ecn_scrap_rework": float(ecn_scrap),
                "note": "采购/外协实际相对预算价差；ECN报废已在变更段列示时做去重",
            },
        },
        {
            "code": BRIDGE_LABOR_TRAVEL,
            "label": LEAK_LABELS[BRIDGE_LABOR_TRAVEL],
            "amount": float(labor_variance),
            "sign": "+/-",
            "detail": {
                "budget_labor_travel": float(budget_labor),
                "actual_labor_travel": float(actual_labor),
            },
        },
    ]
    if residual != ZERO:
        bridges.append(
            {
                "code": "RESIDUAL",
                "label": "其他/归类残差",
                "amount": float(residual),
                "sign": "+/-",
                "detail": {"note": "保证瀑布对账到实际终验毛利"},
            }
        )

    bridges.append(
        {
            "code": BRIDGE_ACTUAL_MARGIN,
            "label": "实际终验毛利",
            "amount": float(actual_margin),
            "sign": "=",
            "detail": {
                "revenue_ex_tax": float(revenue_ex_tax),
                "cogs_amount": float(actual_cogs),
                "margin_rate": float(actual_rate),
                "excludes_after_sales": True,
            },
        }
    )

    # 漏损归因（对毛利的负向影响取正数便于排行）
    leak_attribution = []
    for code in LEAK_KEYS:
        amount = {
            BRIDGE_PRESALE_GAP: presale_gap,
            BRIDGE_ECN_VO: ecn_vo_net,
            BRIDGE_SUPPLY_CHAIN: supply_variance,
            BRIDGE_LABOR_TRAVEL: labor_variance,
        }[code]
        # 负值表示侵蚀毛利
        erosion = money(-amount) if amount < 0 else ZERO
        contribution = money(amount) if amount > 0 else ZERO
        leak_attribution.append(
            {
                "code": code,
                "label": LEAK_LABELS[code],
                "bridge_amount": float(amount),
                "erosion_amount": float(erosion),
                "contribution_amount": float(contribution),
            }
        )
    if residual < 0:
        leak_attribution.append(
            {
                "code": "RESIDUAL",
                "label": "其他/归类残差",
                "bridge_amount": float(residual),
                "erosion_amount": float(money(-residual)),
                "contribution_amount": 0.0,
            }
        )

    total_erosion = money(signed_margin - actual_margin)
    erosion_base = money(
        sum((money(x["erosion_amount"]) for x in leak_attribution), ZERO)
    ) or Decimal("0.01")
    for item in leak_attribution:
        item["erosion_share_pct"] = float(
            _rate(money(item["erosion_amount"]), erosion_base)
        )

    top_overruns = _top_overrun_items(compare, ecn_by_type)
    module_reuse = _module_reuse_rate(db, project)

    return {
        "project_id": project.id,
        "project_code": project.project_code,
        "project_name": project.project_name,
        "tenant_id": project.tenant_id,
        "revenue_ex_tax": float(revenue_ex_tax),
        "revenue_basis": revenue.revenue_basis,
        "presale_baseline_cost": float(presale),
        "initiation_budget_cost": float(initiation),
        "actual_cogs": float(actual_cogs),
        "signed_baseline_margin": float(signed_margin),
        "signed_baseline_margin_rate": float(signed_rate),
        "actual_final_margin": float(actual_margin),
        "actual_final_margin_rate": float(actual_rate),
        "margin_erosion_amount": float(total_erosion),
        "margin_erosion_rate_pts": float(money(signed_rate - actual_rate)),
        "bridges": bridges,
        "leak_attribution": leak_attribution,
        "after_sales_expense": {
            "code": BRIDGE_AFTER_SALES,
            "label": "终验后售后期间费用",
            "amount": float(after_sales_total),
            "in_cogs": False,
            "reduces_gross_margin": False,
            "accounting_treatment": "AFTER_SALES_EXPENSE",
            "items": after_sales_items,
            "note": "终验后物料/人工/差旅仅作期间费用列示，严禁计入 COGS 或扣减项目毛利",
        },
        "dual_allocation_net_contribution": dual,
        "top_overrun_items": top_overruns,
        "module_reuse_rate": module_reuse,
        "final_acceptance_cutoff_date": compare.get("final_acceptance_cutoff_date"),
        "allocation_scheme": allocation_scheme
        if allocation_scheme in ALLOWED_ALLOCATION_SCHEMES
        else ALLOCATION_STANDARD,
        "hard_rules": {
            "after_sales_in_cogs": False,
            "after_sales_reduces_gross_margin": False,
            "gross_margin_formula": "revenue_ex_tax - pre_acceptance_cogs",
        },
    }


def _top_overrun_items(
    compare: Dict[str, Any], ecn_by_type: Dict[str, float]
) -> List[Dict[str, Any]]:
    rows = []
    for cat in compare.get("category_breakdown") or []:
        variance = money(cat.get("execution_variance") or 0)
        if variance <= 0:
            continue
        rows.append(
            {
                "kind": "CATEGORY",
                "code": cat.get("cost_category"),
                "label": cat.get("cost_item"),
                "overrun_amount": float(variance),
                "presale": float(money(cat.get("presale_estimate") or 0)),
                "budget": float(money(cat.get("initiation_budget") or 0)),
                "actual": float(money(cat.get("actual_cost") or 0)),
            }
        )
    for ctype, amt in ecn_by_type.items():
        if amt <= 0:
            continue
        rows.append(
            {
                "kind": "ECN",
                "code": ctype,
                "label": f"ECN-{ctype}",
                "overrun_amount": float(money(amt)),
            }
        )
    rows.sort(key=lambda x: x["overrun_amount"], reverse=True)
    return rows[:5]


def assert_after_sales_not_in_gross(result: Dict[str, Any]) -> None:
    """硬断言辅助：终验后费用不得影响毛利。"""
    after = result.get("after_sales_expense") or {}
    assert after.get("in_cogs") is False
    assert after.get("reduces_gross_margin") is False
    gross = money(result.get("actual_final_margin") or 0)
    revenue = money(result.get("revenue_ex_tax") or 0)
    cogs = money(result.get("actual_cogs") or 0)
    assert money(revenue - cogs) == gross
