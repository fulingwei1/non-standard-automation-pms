# -*- coding: utf-8 -*-
"""项目毛利/净利统一财务口径单元测试。"""

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.project_profit_accounting.constants import (
    DEFAULT_VAT_RATE,
    ENTRY_ACCRUAL,
    ENTRY_REVERSE,
    ENTRY_UTILIZE,
    REVENUE_BASIS_CONTRACT_NET,
    REVENUE_BASIS_GROSS_DERIVED,
)
from app.services.project_profit_accounting.cutoff import resolve_final_acceptance_cutoff
from app.services.project_profit_accounting.profit import (
    calculate_project_profit,
    company_financial_metrics,
)
from app.services.project_profit_accounting.revenue import resolve_revenue_ex_tax
from app.services.project_profit_accounting.warranty import (
    accrue_on_final_acceptance,
    offset_with_expense,
    reverse_remaining,
)


def _project(**kwargs):
    defaults = dict(
        id=1,
        tenant_id=10,
        project_code="PJ250101001",
        project_name="Demo",
        contract_amount=Decimal("1130000.00"),
        contract_id=None,
        warranty_start_date=None,
        product_category="自动化",
        project_type=None,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_revenue_prefers_contract_net():
    db = MagicMock()
    project = _project(contract_id=5)
    contract = SimpleNamespace(
        id=5,
        amount_without_tax=Decimal("1000000.00"),
        amount_with_tax=Decimal("1130000.00"),
        total_amount=Decimal("1130000.00"),
        tax_rate=Decimal("13.00"),
        tax_amount=Decimal("130000.00"),
    )
    db.query.return_value.filter.return_value.first.return_value = contract

    result = resolve_revenue_ex_tax(db, project)
    assert result.revenue_basis == REVENUE_BASIS_CONTRACT_NET
    assert result.revenue_ex_tax == Decimal("1000000.00")
    assert result.tax_rate == Decimal("13.00")


def test_revenue_derives_from_gross_with_default_vat():
    db = MagicMock()
    project = _project(contract_id=None, contract_amount=Decimal("1130000.00"))
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    result = resolve_revenue_ex_tax(db, project)
    assert result.revenue_basis == REVENUE_BASIS_GROSS_DERIVED
    assert result.tax_rate == DEFAULT_VAT_RATE
    assert result.revenue_ex_tax == Decimal("1000000.00")


def test_cutoff_from_final_acceptance_passed():
    db = MagicMock()
    project = _project(warranty_start_date=date(2026, 7, 1))
    order = SimpleNamespace(
        id=9,
        status="PASSED",
        overall_result="PASSED",
        officially_completed_at=datetime(2026, 6, 15, 10, 0),
        actual_end_date=datetime(2026, 6, 14, 18, 0),
        customer_signed_at=None,
        planned_date=None,
    )
    chain = db.query.return_value.filter.return_value.order_by.return_value
    chain.all.return_value = [order]
    chain.filter.return_value.all.return_value = [order]

    cutoff, oid, source = resolve_final_acceptance_cutoff(db, project)
    assert cutoff == date(2026, 6, 15)
    assert oid == 9
    assert source == "FINAL_ACCEPTANCE"


def test_cutoff_falls_back_to_warranty_start():
    db = MagicMock()
    project = _project(warranty_start_date=date(2026, 8, 1))
    chain = db.query.return_value.filter.return_value.order_by.return_value
    chain.all.return_value = []
    chain.filter.return_value.all.return_value = []

    cutoff, oid, source = resolve_final_acceptance_cutoff(db, project)
    assert cutoff == date(2026, 8, 1)
    assert oid is None
    assert source == "WARRANTY_START"


def test_gross_ignores_post_acceptance_and_net_includes_it():
    db = MagicMock()
    project = _project(
        contract_id=1,
        contract_amount=Decimal("1130000"),
        warranty_start_date=date(2026, 6, 1),
    )

    with patch(
        "app.services.project_profit_accounting.profit.resolve_revenue_ex_tax"
    ) as rev, patch(
        "app.services.project_profit_accounting.profit.resolve_final_acceptance_cutoff"
    ) as cut, patch(
        "app.services.project_profit_accounting.profit.split_project_costs"
    ) as split, patch(
        "app.services.project_profit_accounting.profit.summarize_allocations"
    ) as alloc, patch(
        "app.services.project_profit_accounting.profit.provision_net_impact"
    ) as prov, patch(
        "app.services.project_profit_accounting.profit.list_allocations",
        return_value=[],
    ), patch(
        "app.services.project_profit_accounting.profit.list_ledger",
        return_value=[],
    ), patch(
        "app.services.project_profit_accounting.scheme_config.get_default_scheme",
        return_value="STANDARD_SCIENTIFIC",
    ), patch(
        "app.services.project_profit_accounting.dual_allocation.allocate_common_pools",
        return_value={"by_project": {1: {}}, "methods": {}},
    ):
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.first.return_value = project
        q.all.return_value = [project]
        rev.return_value = SimpleNamespace(
            revenue_ex_tax=Decimal("1000000"),
            revenue_basis=REVENUE_BASIS_CONTRACT_NET,
            tax_rate=Decimal("13"),
            revenue_with_tax=Decimal("1130000"),
            contract_id=1,
            note="ok",
        )
        cut.return_value = (date(2026, 6, 1), 1, "FINAL_ACCEPTANCE")
        split.return_value = {
            "cogs_amount": 600000.0,
            "post_acceptance_amount": 50000.0,
            "selling_expense_amount": 10000.0,
            "cogs_items": [],
            "post_acceptance_items": [],
            "selling_items": [],
        }
        alloc.return_value = {
            "by_class": {"ADMIN": 20000.0},
            "selling_allocated": 0.0,
            "tax_surcharge": 5000.0,
            "period_allocated": 20000.0,
            "total": 25000.0,
        }
        prov.return_value = {
            "accrual": Decimal("20000"),
            "utilize": Decimal("5000"),
            "reverse": Decimal("0"),
            "balance": Decimal("15000"),
            "net_expense": Decimal("20000"),
        }

        result = calculate_project_profit(db, 1, tenant_id=10)

    assert result["gross_profit"] == 400000.0
    assert result["gross_margin_rate"] == 40.0
    assert result["net_profit"] == 295000.0
    assert result["net_margin_rate"] == 29.5
    assert result["post_acceptance_expense"] == 50000.0


def test_warranty_accrue_offset_reverse_flow():
    db = MagicMock()
    project = _project()
    state = {"balance": Decimal("0")}

    def fake_balance(*_a, **_k):
        return state["balance"]

    def make_entry(**kwargs):
        amount = Decimal(str(kwargs["amount"]))
        etype = kwargs["entry_type"]
        if etype == ENTRY_ACCRUAL:
            state["balance"] += amount
        elif etype in (ENTRY_UTILIZE, ENTRY_REVERSE):
            state["balance"] -= amount
        kwargs["balance_after"] = state["balance"]
        return SimpleNamespace(id=101, **kwargs)

    with patch(
        "app.services.project_profit_accounting.warranty.resolve_revenue_ex_tax"
    ) as rev, patch(
        "app.services.project_profit_accounting.warranty.get_provision_rate",
        return_value=Decimal("2.00"),
    ), patch(
        "app.services.project_profit_accounting.warranty.current_balance",
        side_effect=fake_balance,
    ), patch(
        "app.services.project_profit_accounting.warranty.WarrantyProvisionLedger",
        side_effect=make_entry,
    ):
        rev.return_value = SimpleNamespace(
            revenue_ex_tax=Decimal("1000000"),
            revenue_basis=REVENUE_BASIS_CONTRACT_NET,
            tax_rate=Decimal("13"),
            revenue_with_tax=Decimal("1130000"),
            contract_id=1,
            note="ok",
        )
        db.query.return_value.filter.return_value.first.return_value = None

        accrued = accrue_on_final_acceptance(db, project, entry_date=date(2026, 6, 1))
        assert accrued["accrued"] is True
        assert accrued["amount"] == 20000.0
        assert state["balance"] == Decimal("20000.00")

        expense = SimpleNamespace(
            id=3,
            tenant_id=10,
            project_id=1,
            amount=Decimal("15000"),
            expense_date=date(2026, 7, 1),
            source_type="PURCHASE_ORDER",
            source_id=99,
            source_no="PO-1",
            accounting_treatment=None,
            provision_offset_amount=None,
            excess_selling_amount=None,
        )
        offset = offset_with_expense(db, expense)
        assert offset["offset_amount"] == 15000.0
        assert offset["excess_selling_amount"] == 0.0
        assert state["balance"] == Decimal("5000.00")

        reversed_result = reverse_remaining(db, project, entry_date=date(2027, 6, 1))
        assert reversed_result["reversed"] is True
        assert reversed_result["amount"] == 5000.0
        assert state["balance"] == Decimal("0.00")


def test_management_metrics_net_not_equal_gross_when_expenses_exist():
    db = MagicMock()
    project = _project()
    db.query.return_value.filter.return_value.all.return_value = [project]
    db.query.return_value.all.return_value = [project]

    with patch(
        "app.services.project_profit_accounting.profit.calculate_project_profit"
    ) as calc:
        calc.return_value = {
            "revenue_ex_tax": 1000000,
            "cogs_amount": 600000,
            "gross_profit": 400000,
            "gross_margin_rate": 40.0,
            "net_profit": 300000,
            "net_margin_rate": 30.0,
            "final_acceptance_cutoff_date": "2026-06-01",
        }
        metrics = company_financial_metrics(db, tenant_id=10)

    assert metrics["gross_margin_rate"] == 40.0
    assert metrics["net_profit_rate"] == 30.0
    assert metrics["gross_margin_rate"] != metrics["net_profit_rate"]


def test_tenant_isolation_on_profit_lookup():
    db = MagicMock()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = None
    result = calculate_project_profit(db, project_id=1, tenant_id=999)
    assert result == {"error": "项目不存在"}


def test_multi_entry_points_same_gross_margin():
    """同一项目多入口毛利率应一致。"""
    from app.services.profit_analysis_service import ProfitAnalysisService
    from app.services.cost.cost_service import CostService

    db = MagicMock()
    project = _project()
    unified = {
        "revenue_ex_tax": 1000000.0,
        "revenue_basis": REVENUE_BASIS_CONTRACT_NET,
        "tax_rate": 13.0,
        "cogs_amount": 700000.0,
        "gross_profit": 300000.0,
        "gross_margin_rate": 30.0,
        "net_profit": 250000.0,
        "net_margin_rate": 25.0,
        "final_acceptance_cutoff_date": "2026-06-01",
    }

    with patch(
        "app.services.project_profit_accounting.calculate_project_profit",
        return_value=unified,
    ), patch(
        "app.services.dashboard.margin_level_service.get_target_margin",
        return_value=25.0,
    ):
        db.query.return_value.filter.return_value.first.return_value = project
        pas = ProfitAnalysisService(db)
        margin = pas.calculate_gross_margin(1)
        cs = CostService(db)
        with patch.object(cs, "get_project", return_value=project), patch.object(
            cs,
            "get_project_revenue_detail",
            return_value={
                "contract_amount": 1130000,
                "received_amount": 0,
                "invoiced_amount": 0,
            },
        ), patch.object(
            cs,
            "get_cost_breakdown",
            return_value={"cost_by_type": {"MATERIAL": 700000}},
        ):
            cost_profit = cs.get_project_profit_analysis(1)

    assert margin["gross_margin_rate"] == 30.0
    assert cost_profit["gross_margin_rate"] == 30.0
    assert margin["gross_margin_rate"] == cost_profit["profit_margin"]
