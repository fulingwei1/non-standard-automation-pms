# -*- coding: utf-8 -*-
"""采购比价公允性判定引擎单元测试。"""

from decimal import Decimal

import pytest

from app.services.procurement_price_fairness.engine import (
    calculate_deviation_ratio,
    check_comparison_gate,
    check_price_fairness,
    count_valid_quotes,
    is_lowest_quote,
    money,
    requires_three_way_comparison,
    unit_price,
    weighted_average_price,
)


class TestDecimalPrecision:
    def test_money_two_places(self):
        assert money("10000.126") == Decimal("10000.13")
        assert money(10000) == Decimal("10000.00")

    def test_unit_price_four_places(self):
        assert unit_price("12.34567") == Decimal("12.3457")
        assert unit_price(12.3) == Decimal("12.3000")


class TestThreeWayComparisonGate:
    def test_below_threshold_allows_without_three_quotes(self):
        gate = check_comparison_gate(
            estimated_amount=Decimal("9999.99"),
            quotes=[{"unit_price_untaxed": 100, "is_valid": True}],
            threshold=Decimal("10000"),
        )
        assert gate["need_compare"] is False
        assert gate["allowed"] is True

    def test_at_threshold_requires_three_valid_quotes(self):
        quotes = [
            {"unit_price_untaxed": 100, "is_valid": True},
            {"unit_price_untaxed": 110, "is_valid": True},
        ]
        gate = check_comparison_gate(
            estimated_amount=Decimal("10000.00"),
            quotes=quotes,
            threshold=Decimal("10000"),
            min_quote_count=3,
        )
        assert gate["need_compare"] is True
        assert gate["valid_quote_count"] == 2
        assert gate["allowed"] is False
        assert gate["need_single_source"] is True
        assert gate["reason"] == "single_source_reason_required"

    def test_three_valid_quotes_pass(self):
        quotes = [
            {"unit_price_untaxed": 100, "is_valid": True},
            {"unit_price_untaxed": 105, "is_valid": True},
            {"unit_price_untaxed": 108, "is_valid": True},
            {"unit_price_untaxed": 0, "is_valid": True},  # 无效：单价0
            {"unit_price_untaxed": 120, "is_valid": False},  # 无效标记
        ]
        assert count_valid_quotes(quotes) == 3
        gate = check_comparison_gate(
            estimated_amount=Decimal("15000"),
            quotes=quotes,
            min_quote_count=3,
        )
        assert gate["allowed"] is True
        assert gate["reason"] == "enough_quotes"

    def test_single_source_requires_reason_and_approval(self):
        quotes = [{"unit_price_untaxed": 200, "is_valid": True}]
        blocked = check_comparison_gate(
            estimated_amount=20000,
            quotes=quotes,
            is_single_source=True,
            single_source_reason="指定进口品牌无替代",
            single_source_approved=False,
        )
        assert blocked["allowed"] is False
        assert blocked["reason"] == "single_source_approval_required"

        approved = check_comparison_gate(
            estimated_amount=20000,
            quotes=quotes,
            is_single_source=True,
            single_source_reason="指定进口品牌无替代",
            single_source_approved=True,
        )
        assert approved["allowed"] is True
        assert approved["reason"] == "single_source_approved"


class TestHistoryDeviation:
    def test_deviation_over_10_percent_requires_premium(self):
        # 恰好 10% 未超红线；超过 10% 才强制溢价说明
        assert calculate_deviation_ratio(110, 100) == Decimal("0.1000")
        at_line = check_price_fairness(
            award_unit_price=Decimal("110.00"),
            historical_avg_price=Decimal("100.00"),
            quotes=[{"unit_price_untaxed": 110, "is_valid": True}] * 3,
            deviation_threshold=Decimal("0.10"),
            premium_reason=None,
            premium_approved=False,
        )
        assert at_line["over_threshold"] is False

        fairness = check_price_fairness(
            award_unit_price=Decimal("111.00"),
            historical_avg_price=Decimal("100.00"),
            quotes=[
                {"unit_price_untaxed": 111, "is_valid": True},
                {"unit_price_untaxed": 111, "is_valid": True},
                {"unit_price_untaxed": 111, "is_valid": True},
            ],
            deviation_threshold=Decimal("0.10"),
            premium_reason=None,
            premium_approved=False,
        )
        assert fairness["over_threshold"] is True
        assert fairness["allowed"] is False
        assert fairness["reason"] == "premium_reason_required"

    def test_deviation_above_10_with_reason_needs_approval(self):
        fairness = check_price_fairness(
            award_unit_price=Decimal("120"),
            historical_avg_price=Decimal("100"),
            quotes=[{"unit_price_untaxed": 120, "is_valid": True}],
            premium_reason="紧急交期溢价",
            premium_approved=False,
        )
        assert fairness["allowed"] is False
        assert fairness["reason"] == "premium_approval_required"

    def test_premium_approved_allows_award(self):
        fairness = check_price_fairness(
            award_unit_price=Decimal("120"),
            historical_avg_price=Decimal("100"),
            quotes=[{"unit_price_untaxed": 120, "is_valid": True}],
            premium_reason="紧急交期溢价",
            premium_approved=True,
        )
        assert fairness["allowed"] is True
        assert fairness["reason"] == "premium_approved"

    def test_non_lowest_award_requires_premium(self):
        quotes = [
            {"unit_price_untaxed": 90, "is_valid": True},
            {"unit_price_untaxed": 100, "is_valid": True},
            {"unit_price_untaxed": 110, "is_valid": True},
        ]
        assert is_lowest_quote(100, quotes) is False
        fairness = check_price_fairness(
            award_unit_price=100,
            historical_avg_price=100,
            quotes=quotes,
            require_premium_on_non_lowest=True,
            premium_reason=None,
        )
        assert fairness["is_lowest_award"] is False
        assert fairness["need_premium"] is True
        assert fairness["reason"] == "premium_reason_required"

    def test_weighted_average(self):
        avg = weighted_average_price(
            [
                (Decimal("100"), Decimal("2")),
                (Decimal("200"), Decimal("2")),
            ]
        )
        assert avg == Decimal("150.0000")


@pytest.mark.unit
def test_requires_comparison_boundary():
    assert requires_three_way_comparison(Decimal("10000")) is True
    assert requires_three_way_comparison(Decimal("9999.99")) is False
