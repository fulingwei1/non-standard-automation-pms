# -*- coding: utf-8 -*-
"""毛利瀑布穿透与终验复盘单元测试。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.margin_waterfall.bridge import (
    assert_after_sales_not_in_gross,
    build_margin_waterfall,
)
from app.services.margin_waterfall.constants import (
    ALLOCATION_SIMPLE,
    ALLOCATION_STANDARD,
    BRIDGE_ACTUAL_MARGIN,
    BRIDGE_ECN_VO,
    BRIDGE_LABOR_TRAVEL,
    BRIDGE_PRESALE_GAP,
    BRIDGE_SIGNED_BASELINE,
    BRIDGE_SUPPLY_CHAIN,
    POST_MORTEM_APPROVED,
    POST_MORTEM_DRAFT,
)
from app.services.margin_waterfall.post_mortem import (
    approve_post_mortem,
    export_post_mortem,
    generate_draft,
    update_post_mortem,
)
from app.services.margin_waterfall.redlight import build_redlight_board
from app.services.project_profit_accounting.constants import (
    REVENUE_BASIS_CONTRACT_NET,
)
from app.services.project_profit_accounting.revenue import money


def _project(**kwargs):
    defaults = dict(
        id=1,
        tenant_id=10,
        project_code="PJ250101001",
        project_name="Margin Demo",
        contract_amount=Decimal("1130000.00"),
        contract_id=1,
        stage="S6",
        budget_amount=Decimal("650000"),
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _compare_fixture():
    return {
        "presale_estimate": Decimal("650000.00"),
        "initiation_budget": Decimal("700000.00"),
        "actual_cost": Decimal("920000.00"),
        "post_acceptance_expense": Decimal("35000.00"),
        "selling_expense": Decimal("0"),
        "final_acceptance_cutoff_date": "2026-06-15",
        "presale_by_category": {
            "MATERIAL": 400000.0,
            "OUTSOURCING": 100000.0,
            "DESIGN_LABOR": 80000.0,
            "ASSEMBLY_LABOR": 50000.0,
            "FIELD_SERVICE": 20000.0,
            "RISK_RESERVE": 0.0,
            "OTHER": 0.0,
        },
        "initiation_by_category": {
            "MATERIAL": 420000.0,
            "OUTSOURCING": 110000.0,
            "DESIGN_LABOR": 90000.0,
            "ASSEMBLY_LABOR": 55000.0,
            "FIELD_SERVICE": 25000.0,
            "RISK_RESERVE": 0.0,
            "OTHER": 0.0,
        },
        "actual_by_category": {
            "MATERIAL": 520000.0,
            "OUTSOURCING": 150000.0,
            "DESIGN_LABOR": 120000.0,
            "ASSEMBLY_LABOR": 80000.0,
            "FIELD_SERVICE": 50000.0,
            "RISK_RESERVE": 0.0,
            "OTHER": 0.0,
        },
        "category_breakdown": [
            {
                "cost_category": "MATERIAL",
                "cost_item": "外购件/标准件",
                "presale_estimate": Decimal("400000"),
                "initiation_budget": Decimal("420000"),
                "actual_cost": Decimal("520000"),
                "execution_variance": Decimal("100000"),
            },
            {
                "cost_category": "OUTSOURCING",
                "cost_item": "机加工/外协",
                "presale_estimate": Decimal("100000"),
                "initiation_budget": Decimal("110000"),
                "actual_cost": Decimal("150000"),
                "execution_variance": Decimal("40000"),
            },
        ],
    }


def _revenue():
    return SimpleNamespace(
        revenue_ex_tax=Decimal("1000000.00"),
        revenue_basis=REVENUE_BASIS_CONTRACT_NET,
        tax_rate=Decimal("13.00"),
    )


def _patch_waterfall(project, compare=None, vo=Decimal("0"), ecn_total=Decimal("0"), ecn_scrap=Decimal("0")):
    compare = compare or _compare_fixture()
    return [
        patch(
            "app.services.margin_waterfall.bridge.build_three_way_compare",
            return_value=compare,
        ),
        patch(
            "app.services.project_profit_accounting.revenue.resolve_revenue_ex_tax",
            return_value=_revenue(),
        ),
        patch(
            "app.services.margin_waterfall.bridge._vo_net_revenue",
            return_value=money(vo),
        ),
        patch(
            "app.services.margin_waterfall.bridge._ecn_cogs_costs",
            return_value=(money(ecn_total), money(ecn_scrap), {"SCRAP": float(ecn_scrap)}),
        ),
        patch(
            "app.services.margin_waterfall.bridge._module_reuse_rate",
            return_value=42.5,
        ),
        patch(
            "app.services.margin_waterfall.bridge._dual_net_contribution",
            return_value={
                "preferred_scheme": ALLOCATION_STANDARD,
                "standard_scientific": {
                    "net_profit": 50000.0,
                    "net_margin_rate": 5.0,
                    "sales": 10000,
                    "admin": 8000,
                    "finance": 2000,
                    "total_sga": 20000,
                },
                "simple_revenue": {
                    "net_profit": 45000.0,
                    "net_margin_rate": 4.5,
                    "sales": 12000,
                    "admin": 9000,
                    "finance": 4000,
                    "total_sga": 25000,
                },
                "delta": {
                    "net_profit": -5000.0,
                    "net_margin_rate": -0.5,
                    "sales": 2000,
                    "admin": 1000,
                    "finance": 2000,
                },
                "note": "ok",
            },
        ),
        patch(
            "app.services.margin_waterfall.bridge._after_sales_expense",
            return_value=(
                money(compare["post_acceptance_expense"]),
                [
                    {
                        "source": "POST_ACCEPTANCE_SPLIT",
                        "amount": float(compare["post_acceptance_expense"]),
                        "in_cogs": False,
                        "reduces_gross_margin": False,
                        "accounting": "AFTER_SALES_EXPENSE",
                    }
                ],
            ),
        ),
    ]


def test_waterfall_six_bridges_precision():
    db = MagicMock()
    project = _project()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = project

    patches = _patch_waterfall(
        project,
        vo=Decimal("30000"),
        ecn_total=Decimal("80000"),
        ecn_scrap=Decimal("25000"),
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
        result = build_margin_waterfall(db, 1, tenant_id=10)

    assert result["revenue_ex_tax"] == 1000000.0
    # 签约基准毛利 = 1000000 - 650000
    assert result["signed_baseline_margin"] == 350000.0
    assert result["signed_baseline_margin_rate"] == 35.0
    # 实际终验毛利 = 1000000 - 920000
    assert result["actual_final_margin"] == 80000.0
    assert result["actual_final_margin_rate"] == 8.0

    codes = [b["code"] for b in result["bridges"]]
    assert BRIDGE_SIGNED_BASELINE in codes
    assert BRIDGE_PRESALE_GAP in codes
    assert BRIDGE_ECN_VO in codes
    assert BRIDGE_SUPPLY_CHAIN in codes
    assert BRIDGE_LABOR_TRAVEL in codes
    assert BRIDGE_ACTUAL_MARGIN in codes

    # 售前漏项 = 650000 - 700000 = -50000
    gap = next(b for b in result["bridges"] if b["code"] == BRIDGE_PRESALE_GAP)
    assert gap["amount"] == -50000.0

    # ECN/VO = 30000 - 80000 = -50000
    ecn = next(b for b in result["bridges"] if b["code"] == BRIDGE_ECN_VO)
    assert ecn["amount"] == -50000.0

    # 桥接终值对账到实际毛利
    actual_step = next(b for b in result["bridges"] if b["code"] == BRIDGE_ACTUAL_MARGIN)
    assert actual_step["amount"] == result["actual_final_margin"]


def test_after_sales_never_reduces_gross_margin():
    db = MagicMock()
    project = _project()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = project

    patches = _patch_waterfall(project)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
        result = build_margin_waterfall(db, 1, tenant_id=10)

    after = result["after_sales_expense"]
    assert after["amount"] == 35000.0
    assert after["in_cogs"] is False
    assert after["reduces_gross_margin"] is False
    assert after["accounting_treatment"] == "AFTER_SALES_EXPENSE"
    # 毛利公式不含售后
    assert result["actual_final_margin"] == pytest.approx(
        result["revenue_ex_tax"] - result["actual_cogs"]
    )
    assert_after_sales_not_in_gross(result)
    # 售后金额变化不得改变毛利：硬断言毛利与售后解耦
    assert result["actual_final_margin"] == 80000.0
    assert after["amount"] > 0


def test_dual_allocation_schemes_present():
    db = MagicMock()
    project = _project()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = project

    patches = _patch_waterfall(project)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
        standard = build_margin_waterfall(
            db, 1, tenant_id=10, allocation_scheme=ALLOCATION_STANDARD
        )
        simple = build_margin_waterfall(
            db, 1, tenant_id=10, allocation_scheme=ALLOCATION_SIMPLE
        )

    dual_s = standard["dual_allocation_net_contribution"]
    dual_p = simple["dual_allocation_net_contribution"]
    assert dual_s["standard_scientific"]["net_profit"] == 50000.0
    assert dual_s["simple_revenue"]["net_profit"] == 45000.0
    assert dual_s["delta"]["net_profit"] == -5000.0
    # 毛利层不受三费口径影响
    assert standard["actual_final_margin"] == simple["actual_final_margin"]
    assert dual_p["preferred_scheme"] in (
        ALLOCATION_STANDARD,
        ALLOCATION_SIMPLE,
    )


def test_tenant_isolation_rejects_cross_tenant():
    db = MagicMock()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = None

    result = build_margin_waterfall(db, 1, tenant_id=999)
    assert result.get("error")


def test_redlight_board_aggregates_leaks():
    db = MagicMock()
    project = _project()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.order_by.return_value = q
    q.limit.return_value = q
    q.all.return_value = [project]
    q.first.return_value = project

    fake = {
        "project_id": 1,
        "project_code": "PJ250101001",
        "project_name": "Margin Demo",
        "revenue_ex_tax": 1000000.0,
        "signed_baseline_margin": 350000.0,
        "signed_baseline_margin_rate": 35.0,
        "actual_final_margin": 80000.0,
        "actual_final_margin_rate": 8.0,
        "margin_erosion_amount": 270000.0,
        "margin_erosion_rate_pts": 27.0,
        "leak_attribution": [
            {
                "code": BRIDGE_PRESALE_GAP,
                "label": "售前估价/漏项偏差",
                "erosion_amount": 50000.0,
            },
            {
                "code": BRIDGE_SUPPLY_CHAIN,
                "label": "供应链价差与外协报废损耗",
                "erosion_amount": 140000.0,
            },
        ],
        "after_sales_expense": {"amount": 35000.0},
    }
    with patch(
        "app.services.margin_waterfall.redlight.build_margin_waterfall",
        return_value=fake,
    ):
        board = build_redlight_board(db, tenant_id=10, only_erosion=True)

    assert board["kpi"]["redlight_count"] == 1
    assert board["kpi"]["total_margin_erosion"] == 270000.0
    assert board["items"][0]["project_id"] == 1
    assert board["leak_ranking"][0]["code"] == BRIDGE_SUPPLY_CHAIN


def test_post_mortem_generate_approve_export():
    db = MagicMock()
    project = _project()

    waterfall = {
        "signed_baseline_margin": 350000.0,
        "signed_baseline_margin_rate": 35.0,
        "actual_final_margin": 80000.0,
        "actual_final_margin_rate": 8.0,
        "margin_erosion_amount": 270000.0,
        "after_sales_expense": {"amount": 35000.0},
        "module_reuse_rate": 42.5,
        "top_overrun_items": [{"label": "物料", "overrun_amount": 100000}],
        "leak_attribution": [{"code": BRIDGE_SUPPLY_CHAIN, "erosion_amount": 140000}],
        "allocation_scheme": ALLOCATION_STANDARD,
    }

    # generate_draft: project lookup + existing draft lookup
    project_query = MagicMock()
    existing_query = MagicMock()

    def query_side_effect(model):
        name = getattr(model, "__name__", str(model))
        if "ProjectPostMortem" in name:
            return existing_query
        return project_query

    db.query.side_effect = query_side_effect
    project_query.filter.return_value = project_query
    project_query.first.return_value = project
    existing_query.filter.return_value = existing_query
    existing_query.order_by.return_value = existing_query
    existing_query.first.return_value = None

    created = {}

    def add_side_effect(obj):
        created["row"] = obj
        obj.id = 88
        obj.created_at = date.today()
        obj.updated_at = date.today()
        obj.reviewed_at = None
        obj.lessons_learned = None
        obj.improvement_actions = None
        obj.feed_back_to_presale = False
        obj.remark = None
        obj.created_by = 7
        obj.updated_by = 7
        obj.reviewed_by = None

    db.add.side_effect = add_side_effect

    with patch(
        "app.services.margin_waterfall.post_mortem.build_margin_waterfall",
        return_value=waterfall,
    ), patch(
        "app.services.margin_waterfall.post_mortem._delay_reasons",
        return_value=[{"reason": "长周期物料", "count": 2, "source": "ISSUE"}],
    ):
        draft = generate_draft(
            db, project_id=1, tenant_id=10, user_id=7
        )

    assert draft["status"] == POST_MORTEM_DRAFT
    assert draft["contracted_margin_rate"] == 35.0
    assert draft["actual_margin_rate"] == 8.0
    assert draft["after_sales_expense"] == 35000.0
    assert draft["id"] == 88

    row = created["row"]
    row.status = POST_MORTEM_DRAFT
    row.tenant_id = 10
    row.project_id = 1
    row.report_no = draft["report_no"]
    row.contracted_margin_amount = Decimal("350000")
    row.contracted_margin_rate = Decimal("35")
    row.actual_margin_amount = Decimal("80000")
    row.actual_margin_rate = Decimal("8")
    row.margin_erosion_amount = Decimal("270000")
    row.after_sales_expense = Decimal("35000")
    row.module_reuse_rate = Decimal("42.5")
    row.waterfall_snapshot_json = "{}"
    row.top_overrun_items_json = "[]"
    row.top_delay_reasons_json = "[]"
    row.leak_attribution_json = "[]"
    row.allocation_scheme = ALLOCATION_STANDARD

    # update
    existing_query.first.return_value = row
    updated = update_post_mortem(
        db,
        post_mortem_id=88,
        tenant_id=10,
        user_id=7,
        lessons_learned="售前漏项需强制复核",
        improvement_actions="BOM 评审增加标准件占比检查",
        feed_back_to_presale=True,
    )
    assert updated["lessons_learned"] == "售前漏项需强制复核"
    assert updated["feed_back_to_presale"] is True

    # approve
    approved = approve_post_mortem(
        db, post_mortem_id=88, tenant_id=10, user_id=9
    )
    assert approved["status"] == POST_MORTEM_APPROVED

    # cross-tenant reject
    existing_query.first.return_value = None
    denied = approve_post_mortem(
        db, post_mortem_id=88, tenant_id=999, user_id=9
    )
    assert denied.get("error")

    # export
    existing_query.first.return_value = row
    row.status = POST_MORTEM_APPROVED
    exported = export_post_mortem(
        db, post_mortem_id=88, tenant_id=10, fmt="markdown"
    )
    assert exported["format"] == "markdown"
    assert "项目复盘报告" in exported["content"]
    assert "终验后售后期间费用" in exported["content"]
