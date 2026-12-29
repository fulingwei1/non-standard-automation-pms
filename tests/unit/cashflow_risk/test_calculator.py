# -*- coding: utf-8 -*-
"""资金占用与净毛利测算纯函数单测。"""

from decimal import Decimal

import pytest

from app.services.cashflow_risk.calculator import (
    calculate_capital_occupation,
    parse_payment_scheme,
    risk_level_for,
)


def test_parse_scheme_3331():
    assert parse_payment_scheme("3-3-3-1") == [
        Decimal("30"),
        Decimal("30"),
        Decimal("30"),
        Decimal("10"),
    ]


def test_parse_scheme_0541_zero_advance():
    assert parse_payment_scheme("0-5-4-1") == [
        Decimal("0"),
        Decimal("50"),
        Decimal("40"),
        Decimal("10"),
    ]


def test_parse_scheme_percent():
    assert parse_payment_scheme("30-40-25-5") == [
        Decimal("30"),
        Decimal("40"),
        Decimal("25"),
        Decimal("5"),
    ]


def test_calculate_3331_basic():
    result = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=700000,
        payment_scheme="3-3-3-1",
        annual_capital_cost_rate=6,
        net_margin_redline=15,
    )
    assert result["payment_scheme"] == "3-3-3-1"
    assert result["gross_margin_before"] == 30.0
    assert result["peak_occupation"] >= 0
    assert result["interest_cost"] >= 0
    assert result["net_margin_after"] <= result["gross_margin_before"]
    assert result["risk_level"] in ("GREEN", "YELLOW", "RED")


def test_zero_advance_marks_red():
    result = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=700000,
        payment_scheme="0-5-4-1",
        annual_capital_cost_rate=6,
        net_margin_redline=15,
    )
    assert result["risk_level"] == "RED"
    assert "ZERO_ADVANCE" in result["risk_flags"]
    # 0 预付款通常峰值垫资更高
    high = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=700000,
        payment_scheme="3-3-3-1",
    )
    assert result["peak_occupation"] >= high["peak_occupation"]


def test_net_margin_below_redline():
    result = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=900000,
        payment_scheme="0-5-4-1",
        annual_capital_cost_rate=12,
        net_margin_redline=15,
        payment_node_days=[0, 180, 300, 500],
        cost_schedule=[
            {"phase": "MATERIAL", "ratio": 50, "day": 10},
            {"phase": "MANUFACTURE", "ratio": 50, "day": 40},
        ],
    )
    assert result["risk_level"] == "RED"
    assert "NET_MARGIN_BELOW_REDLINE" in result["risk_flags"] or result[
        "net_margin_after"
    ] < 15


def test_risk_level_helper():
    assert (
        risk_level_for(
            net_margin_after=Decimal("20"),
            redline=Decimal("15"),
            advance_ratio=Decimal("0"),
            peak_occupation=Decimal("100"),
            contract_amount=Decimal("1000"),
        )
        == "RED"
    )
    assert (
        risk_level_for(
            net_margin_after=Decimal("10"),
            redline=Decimal("15"),
            advance_ratio=Decimal("30"),
            peak_occupation=Decimal("100"),
            contract_amount=Decimal("1000"),
        )
        == "RED"
    )
    assert (
        risk_level_for(
            net_margin_after=Decimal("25"),
            redline=Decimal("15"),
            advance_ratio=Decimal("30"),
            peak_occupation=Decimal("100"),
            contract_amount=Decimal("1000"),
        )
        == "GREEN"
    )


def test_compare_interest_longer_cycle_higher():
    short = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=700000,
        payment_scheme="3-3-3-1",
        payment_node_days=[0, 60, 90, 120],
    )
    long = calculate_capital_occupation(
        contract_amount=1000000,
        total_cost=700000,
        payment_scheme="3-3-3-1",
        payment_node_days=[0, 180, 300, 400],
    )
    assert long["interest_cost"] >= short["interest_cost"]


def test_invalid_scheme():
    with pytest.raises(ValueError):
        parse_payment_scheme("")
    with pytest.raises(ValueError):
        calculate_capital_occupation(contract_amount=0, total_cost=1)
