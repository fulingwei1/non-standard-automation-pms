"""存货库龄分层、呆滞识别、NRV/按龄段计提 Decimal 精度单元测试。"""

from datetime import date
from decimal import Decimal

import pytest

from app.services.inventory_aging_impairment.rules import (
    aging_bucket,
    aging_days,
    disposal_for,
    infer_stale_reason,
    map_inventory_class,
    money,
    period_bounds,
    provision_amount,
    rate_value,
)


class TestAgingBuckets:
    def test_boundary_0_90(self):
        assert aging_bucket(0) == "0_90"
        assert aging_bucket(90) == "0_90"
        assert aging_bucket(91) == "91_180"

    def test_boundary_91_180(self):
        assert aging_bucket(180) == "91_180"
        assert aging_bucket(181) == "181_365"

    def test_boundary_181_365(self):
        assert aging_bucket(365) == "181_365"
        assert aging_bucket(366) == "1_2Y"

    def test_boundary_1_2y(self):
        assert aging_bucket(730) == "1_2Y"
        assert aging_bucket(731) == "OVER_2Y"

    def test_aging_days_none_inbound(self):
        assert aging_days(None, date(2026, 12, 28)) == 0

    def test_aging_days_positive(self):
        assert aging_days(date(2026, 1, 1), date(2026, 12, 28)) == 361


class TestProvisionDecimal:
    def test_rate_1_2y_30_percent(self):
        amount = provision_amount(
            Decimal("10000.00"), Decimal("0.30"), None, "RATE"
        )
        assert amount == Decimal("3000.00")
        assert isinstance(amount, Decimal)

    def test_rate_over_2y_100_percent(self):
        amount = provision_amount(
            Decimal("2500.55"), Decimal("1.00"), None, "RATE"
        )
        assert amount == Decimal("2500.55")

    def test_nrv_lower_of_cost(self):
        # max(0, 账面成本 - NRV)
        amount = provision_amount(
            Decimal("1000.00"), Decimal("0"), Decimal("700.00"), "NRV"
        )
        assert amount == Decimal("300.00")

    def test_nrv_when_nrv_higher_than_cost(self):
        amount = provision_amount(
            Decimal("1000.00"), Decimal("0"), Decimal("1200.00"), "NRV"
        )
        assert amount == Decimal("0.00")

    def test_max_takes_higher_of_rate_and_nrv(self):
        # rate 10% = 100; NRV gap = 250 → MAX = 250
        amount = provision_amount(
            Decimal("1000.00"),
            Decimal("0.10"),
            Decimal("750.00"),
            "MAX",
        )
        assert amount == Decimal("250.00")

    def test_money_half_up(self):
        assert money("10.005") == Decimal("10.01")
        assert money("10.004") == Decimal("10.00")

    def test_invalid_rate(self):
        with pytest.raises(ValueError):
            rate_value("1.5")


class TestStaleRecognition:
    def test_over_2y_is_stale(self):
        reason = infer_stale_reason(
            aging_bucket_code="OVER_2Y",
            last_issue=date(2026, 1, 1),
            as_of=date(2026, 12, 28),
        )
        assert reason == "OVER_PURCHASE"
        assert disposal_for(reason) == "RETURN_SUPPLIER"

    def test_no_issue_long_time(self):
        reason = infer_stale_reason(
            aging_bucket_code="1_2Y",
            last_issue=date(2025, 1, 1),
            as_of=date(2026, 12, 28),
        )
        assert reason == "OVER_PURCHASE"

    def test_ecn_leftover(self):
        reason = infer_stale_reason(
            aging_bucket_code="0_90",
            last_issue=date(2026, 12, 1),
            as_of=date(2026, 12, 28),
            ecn_leftover=True,
        )
        assert reason == "ECN_LEFTOVER"
        assert disposal_for(reason) == "TRANSFER_REUSE"

    def test_project_cancelled(self):
        reason = infer_stale_reason(
            aging_bucket_code="91_180",
            last_issue=None,
            as_of=date(2026, 12, 28),
            project_cancelled=True,
        )
        assert reason == "PROJECT_CANCELLED"

    def test_quality_hold(self):
        reason = infer_stale_reason(
            aging_bucket_code="0_90",
            last_issue=date(2026, 12, 20),
            as_of=date(2026, 12, 28),
            status="LOCKED",
        )
        assert reason == "QUALITY_HOLD"
        assert disposal_for(reason) == "SCRAP"

    def test_fresh_stock_not_stale(self):
        reason = infer_stale_reason(
            aging_bucket_code="0_90",
            last_issue=date(2026, 12, 20),
            as_of=date(2026, 12, 28),
        )
        assert reason is None


class TestClassMappingAndPeriod:
    def test_map_chinese_classes(self):
        assert map_inventory_class("原材料") == "RAW_MATERIAL"
        assert map_inventory_class("在制品") == "WIP"
        assert map_inventory_class("自制半成品") == "SEMI_FINISHED"
        assert map_inventory_class("发出商品") == "GOODS_SHIPPED"
        assert map_inventory_class("库存商品") == "FINISHED_GOODS"

    def test_period_bounds(self):
        start, end = period_bounds("2026-12")
        assert start == date(2026, 12, 1)
        assert end == date(2026, 12, 31)

    def test_invalid_period(self):
        with pytest.raises(ValueError):
            period_bounds("2026-13")
