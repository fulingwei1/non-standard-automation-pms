# -*- coding: utf-8 -*-
"""三费分摊双口径与差异对照测试。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.project_profit_accounting.constants import (
    EXPENSE_CLASS_ADMIN,
    EXPENSE_CLASS_FINANCE,
    EXPENSE_CLASS_SELLING,
    SCHEME_SIMPLE_REVENUE,
    SCHEME_STANDARD_SCIENTIFIC,
)
from app.services.project_profit_accounting.comparison_export import (
    export_comparison_csv,
)
from app.services.project_profit_accounting.dual_allocation import (
    _allocate_by_shares,
    allocate_common_pools,
    apply_scheme_to_project_profit,
    compare_allocation_schemes,
)
from app.services.project_profit_accounting.drivers import project_capital_occupation
from app.services.project_profit_accounting.scheme_config import (
    get_default_scheme,
    list_scheme_audits,
    set_default_scheme,
)


def _project(pid=1, code="PJ1", name="A"):
    return SimpleNamespace(
        id=pid,
        tenant_id=10,
        project_code=code,
        project_name=name,
        contract_amount=Decimal("1130000"),
        contract_id=None,
        warranty_start_date=None,
    )


def test_allocate_by_shares_conserves_total():
    shares = [(1, 0.3333), (2, 0.3333), (3, 0.3334)]
    result = _allocate_by_shares(Decimal("100.00"), shares, [1, 2, 3])
    assert sum(result.values()) == Decimal("100.00")


def test_standard_vs_simple_formulas():
    db = MagicMock()
    projects = [_project(1, "PJ1"), _project(2, "PJ2")]
    pools = {
        EXPENSE_CLASS_SELLING: Decimal("10000"),
        EXPENSE_CLASS_ADMIN: Decimal("20000"),
        EXPENSE_CLASS_FINANCE: Decimal("30000"),
    }
    drivers = {
        "projects": {
            1: {
                "project_id": 1,
                "revenue_share": 0.6,
                "hours_share": 0.2,
                "capital_share": 0.8,
                "revenue_ex_tax": 600000.0,
                "hours": 20.0,
                "capital": 80000.0,
                "capital_detail": {},
                "capital_share_fallback": None,
                "capital_share_note": None,
            },
            2: {
                "project_id": 2,
                "revenue_share": 0.4,
                "hours_share": 0.8,
                "capital_share": 0.2,
                "revenue_ex_tax": 400000.0,
                "hours": 80.0,
                "capital": 20000.0,
                "capital_detail": {},
                "capital_share_fallback": None,
                "capital_share_note": None,
            },
        },
        "totals": {
            "revenue_ex_tax": 1000000.0,
            "hours": 100.0,
            "capital": 100000.0,
            "capital_fallback_to_revenue": False,
        },
    }

    with patch(
        "app.services.project_profit_accounting.dual_allocation.collect_project_drivers",
        return_value=drivers,
    ):
        sci = allocate_common_pools(
            db,
            tenant_id=10,
            projects=projects,
            scheme=SCHEME_STANDARD_SCIENTIFIC,
            pools=pools,
        )
        simple = allocate_common_pools(
            db,
            tenant_id=10,
            projects=projects,
            scheme=SCHEME_SIMPLE_REVENUE,
            pools=pools,
        )

    # Sales both by revenue
    assert sci["by_project"][1]["sales_allocated"] == 6000.0
    assert simple["by_project"][1]["sales_allocated"] == 6000.0
    # Admin: scientific by hours, simple by revenue
    assert sci["by_project"][1]["admin_allocated"] == 4000.0  # 20% * 20000
    assert simple["by_project"][1]["admin_allocated"] == 12000.0  # 60% * 20000
    # Finance: scientific by capital, simple by revenue
    assert sci["by_project"][1]["finance_allocated"] == 24000.0  # 80% * 30000
    assert simple["by_project"][1]["finance_allocated"] == 18000.0  # 60% * 30000

    # Conservation
    for scheme_result in (sci, simple):
        for key, pool_key in (
            ("sales_allocated", EXPENSE_CLASS_SELLING),
            ("admin_allocated", EXPENSE_CLASS_ADMIN),
            ("finance_allocated", EXPENSE_CLASS_FINANCE),
        ):
            total = sum(v[key] for v in scheme_result["by_project"].values())
            assert abs(total - float(pools[pool_key])) < 0.02


def test_capital_occupation_floor_and_zero_fallback_note():
    db = MagicMock()
    project = _project()
    with patch(
        "app.services.project_profit_accounting.drivers.resolve_final_acceptance_cutoff",
        return_value=(None, None, "NOT_FINALIZED"),
    ), patch(
        "app.services.project_profit_accounting.drivers.split_project_costs",
        return_value={"cogs_amount": 1000.0},
    ):
        # AR negative after advance > invoiced-received handled by floor
        plan = SimpleNamespace(
            invoice_amount=Decimal("100"),
            actual_amount=Decimal("500"),
            payment_type="ADVANCE",
        )
        db.query.return_value.filter.return_value.all.return_value = [plan]
        info = project_capital_occupation(db, project)
    # wip=1000, ar=max(100-500,0)=0, advance=500 → max(1000+0-500,0)=500
    assert info["capital_occupation"] == 500.0
    assert info["wip_or_unsettled_cogs"] == 1000.0


def test_delta_equals_scheme_difference():
    base = {
        "revenue_ex_tax": Decimal("1000000"),
        "cogs": Decimal("600000"),
        "gross_profit": Decimal("400000"),
        "post_acceptance": Decimal("0"),
        "warranty_net": Decimal("0"),
        "selling_direct": Decimal("10000"),
        "admin_direct": Decimal("0"),
        "finance_direct": Decimal("0"),
        "rd_direct": Decimal("0"),
        "tax_surcharge": Decimal("0"),
    }
    sci = apply_scheme_to_project_profit(
        base, {"sales_allocated": 6000, "admin_allocated": 4000, "finance_allocated": 24000}
    )
    simple = apply_scheme_to_project_profit(
        base,
        {"sales_allocated": 6000, "admin_allocated": 12000, "finance_allocated": 18000},
    )
    assert abs(
        (simple["net_profit"] - sci["net_profit"])
        - (
            (sci["admin"] - simple["admin"])
            + (sci["finance"] - simple["finance"])
            + (sci["sales"] - simple["sales"])
        )
    ) < 0.02
    assert round(simple["admin"] - sci["admin"], 2) == 8000.0
    assert round(simple["finance"] - sci["finance"], 2) == -6000.0


def test_compare_deltas_and_conservation_and_csv():
    db = MagicMock()
    projects = [_project(1), _project(2)]
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.order_by.return_value = q
    q.limit.return_value = q
    q.all.return_value = projects

    sci_alloc = {
        "scheme": SCHEME_STANDARD_SCIENTIFIC,
        "scheme_label": "标准科学版",
        "methods": {},
        "pools": {"SELLING": 10000, "ADMIN": 20000, "FINANCE": 30000},
        "drivers_totals": {"capital_fallback_to_revenue": False},
        "by_project": {
            1: {
                "sales_allocated": 6000.0,
                "admin_allocated": 4000.0,
                "finance_allocated": 24000.0,
                "total_allocated": 34000.0,
                "driver": {
                    "revenue_share": 0.6,
                    "hours_share": 0.2,
                    "capital_share": 0.8,
                    "capital": 80000,
                    "hours": 20,
                    "capital_detail": {},
                },
            },
            2: {
                "sales_allocated": 4000.0,
                "admin_allocated": 16000.0,
                "finance_allocated": 6000.0,
                "total_allocated": 26000.0,
                "driver": {
                    "revenue_share": 0.4,
                    "hours_share": 0.8,
                    "capital_share": 0.2,
                    "capital": 20000,
                    "hours": 80,
                    "capital_detail": {},
                },
            },
        },
    }
    simple_alloc = {
        "scheme": SCHEME_SIMPLE_REVENUE,
        "scheme_label": "极简一致版",
        "methods": {},
        "pools": sci_alloc["pools"],
        "drivers_totals": sci_alloc["drivers_totals"],
        "by_project": {
            1: {
                "sales_allocated": 6000.0,
                "admin_allocated": 12000.0,
                "finance_allocated": 18000.0,
                "total_allocated": 36000.0,
                "driver": sci_alloc["by_project"][1]["driver"],
            },
            2: {
                "sales_allocated": 4000.0,
                "admin_allocated": 8000.0,
                "finance_allocated": 12000.0,
                "total_allocated": 24000.0,
                "driver": sci_alloc["by_project"][2]["driver"],
            },
        },
    }

    base = {
        "revenue_ex_tax": Decimal("500000"),
        "cogs": Decimal("300000"),
        "gross_profit": Decimal("200000"),
        "post_acceptance": Decimal("0"),
        "warranty_net": Decimal("0"),
        "selling_direct": Decimal("0"),
        "admin_direct": Decimal("0"),
        "finance_direct": Decimal("0"),
        "rd_direct": Decimal("0"),
        "tax_surcharge": Decimal("0"),
    }

    with patch(
        "app.services.project_profit_accounting.dual_allocation.load_common_pools",
        return_value={
            EXPENSE_CLASS_SELLING: Decimal("10000"),
            EXPENSE_CLASS_ADMIN: Decimal("20000"),
            EXPENSE_CLASS_FINANCE: Decimal("30000"),
        },
    ), patch(
        "app.services.project_profit_accounting.dual_allocation.allocate_common_pools",
        side_effect=[sci_alloc, simple_alloc],
    ), patch(
        "app.services.project_profit_accounting.dual_allocation._project_base_profit_components",
        return_value=base,
    ), patch(
        "app.services.project_profit_accounting.dual_allocation.get_default_scheme",
        return_value=SCHEME_STANDARD_SCIENTIFIC,
    ):
        result = compare_allocation_schemes(db, tenant_id=10)

    assert result["conservation"]["conserved"] is True
    item = result["items"][0]
    assert round(
        item["delta"]["delta_admin"], 2
    ) == round(
        item["SIMPLE_REVENUE"]["admin"] - item["STANDARD_SCIENTIFIC"]["admin"], 2
    )
    assert round(
        item["delta"]["delta_net_profit"], 2
    ) == round(
        item["SIMPLE_REVENUE"]["net_profit"] - item["STANDARD_SCIENTIFIC"]["net_profit"],
        2,
    )
    csv_text = export_comparison_csv(result)
    assert "delta_admin" in csv_text
    assert "PJ1" in csv_text


def test_scheme_change_writes_audit_with_tenant_isolation():
    db = MagicMock()
    # first call: no existing setting
    db.query.return_value.filter.return_value.first.return_value = None

    created = []

    def add(obj):
        created.append(obj)

    db.add.side_effect = add

    result = set_default_scheme(
        db,
        tenant_id=10,
        new_scheme=SCHEME_SIMPLE_REVENUE,
        changed_by=7,
        change_reason="年度会计政策评估",
        fiscal_year=2026,
    )
    assert result["changed"] is True
    assert result["new_scheme"] == SCHEME_SIMPLE_REVENUE
    assert any(getattr(o, "change_reason", None) == "年度会计政策评估" for o in created)
    assert any(getattr(o, "tenant_id", None) == 10 for o in created)

    # get_default falls back when missing
    db.query.return_value.filter.return_value.first.return_value = None
    assert get_default_scheme(db, tenant_id=99) == SCHEME_STANDARD_SCIENTIFIC


def test_list_scheme_audits_filters_tenant():
    db = MagicMock()
    row = SimpleNamespace(
        id=1,
        fiscal_year=2026,
        old_scheme=SCHEME_STANDARD_SCIENTIFIC,
        new_scheme=SCHEME_SIMPLE_REVENUE,
        change_reason="test",
        changed_by=1,
        changed_at=date(2026, 1, 2),
    )
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = [row]
    items = list_scheme_audits(db, tenant_id=10, fiscal_year=2026)
    assert items[0]["new_scheme"] == SCHEME_SIMPLE_REVENUE
    q.filter.assert_called()
