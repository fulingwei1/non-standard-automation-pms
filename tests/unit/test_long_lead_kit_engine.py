# -*- coding: utf-8 -*-
"""长交期齐套红绿灯判定引擎单元测试。"""

from datetime import date, timedelta

import pytest

from app.services.long_lead_kit.engine import (
    CountdownAlert,
    TrafficLight,
    calc_critical_kit_rate,
    calc_latest_kit_date,
    calc_physical_kit_rate,
    calc_stop_line_delay_days,
    calculate_buffer_days,
    calculate_delay_days,
    determine_countdown_alert,
    determine_item_traffic_light,
    coerce_date,
    determine_project_traffic_light,
    early_lock_status_from_context,
    is_long_lead_material,
    summarize_station_readiness,
)


class TestIsLongLeadMaterial:
    def test_threshold_default_30(self):
        assert is_long_lead_material(30) is True
        assert is_long_lead_material(29) is False
        assert is_long_lead_material(45) is True

    def test_custom_threshold(self):
        assert is_long_lead_material(14, threshold_days=14) is True
        assert is_long_lead_material(13, threshold_days=14) is False

    def test_mark_override(self):
        assert is_long_lead_material(5, mark_is_long_lead=True) is True
        assert is_long_lead_material(60, mark_is_long_lead=False) is False

    def test_lead_time_override(self):
        assert is_long_lead_material(5, lead_time_override=30) is True
        assert is_long_lead_material(60, lead_time_override=10) is False


class TestDelayAndBuffer:
    def test_delay_days_with_late_eta(self):
        required = date(2026, 12, 1)
        eta = date(2026, 12, 10)
        assert calculate_delay_days(eta=eta, required_date=required) == 9

    def test_delay_days_kitted_is_zero(self):
        assert (
            calculate_delay_days(
                eta=date(2026, 12, 20),
                required_date=date(2026, 12, 1),
                is_kitted=True,
            )
            == 0
        )

    def test_delay_days_no_eta_uses_today(self):
        required = date(2026, 12, 1)
        today = date(2026, 12, 5)
        assert calculate_delay_days(eta=None, required_date=required, today=today) == 4

    def test_buffer_days(self):
        required = date(2026, 12, 20)
        eta = date(2026, 12, 10)
        assert calculate_buffer_days(eta=eta, required_date=required) == 10


class TestCountdownT14T7:
    def test_t14_yellow_window(self):
        start = date(2026, 12, 29)
        today = date(2026, 12, 20)  # 9 days before → within T-14, outside T-7
        alert = determine_countdown_alert(
            start_date=start, today=today, is_kitted=False, eta=date(2026, 12, 30)
        )
        assert alert == CountdownAlert.T14.value

    def test_t7_red_window(self):
        start = date(2026, 12, 29)
        today = date(2026, 12, 25)  # 4 days before
        alert = determine_countdown_alert(
            start_date=start, today=today, is_kitted=False, eta=None
        )
        assert alert == CountdownAlert.T7.value

    def test_none_when_kitted(self):
        alert = determine_countdown_alert(
            start_date=date(2026, 12, 29),
            today=date(2026, 12, 25),
            is_kitted=True,
        )
        assert alert == CountdownAlert.NONE.value

    def test_none_outside_window(self):
        alert = determine_countdown_alert(
            start_date=date(2027, 2, 1),
            today=date(2026, 12, 1),
            is_kitted=False,
        )
        assert alert == CountdownAlert.NONE.value


class TestItemTrafficLight:
    def test_green_when_kitted(self):
        light = determine_item_traffic_light(
            is_kitted=True,
            has_purchase_order=False,
            eta=None,
            required_date=date(2026, 1, 1),
        )
        assert light == TrafficLight.GREEN.value

    def test_red_when_eta_late(self):
        today = date(2026, 12, 1)
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=date(2026, 12, 20),
            required_date=date(2026, 12, 10),
            today=today,
        )
        assert light == TrafficLight.RED.value

    def test_red_on_t7_countdown(self):
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=date(2026, 12, 28),
            required_date=date(2026, 12, 29),
            today=date(2026, 12, 25),
            countdown_alert="T7",
        )
        assert light == TrafficLight.RED.value

    def test_yellow_on_t14_countdown(self):
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=date(2026, 12, 28),
            required_date=date(2026, 12, 29),
            today=date(2026, 12, 20),
            countdown_alert="T14",
            buffer_threshold_days=5,
        )
        assert light == TrafficLight.YELLOW.value

    def test_yellow_when_no_po(self):
        today = date(2026, 12, 1)
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=False,
            eta=None,
            required_date=date(2026, 12, 20),
            today=today,
        )
        assert light == TrafficLight.YELLOW.value

    def test_green_when_eta_ok_and_buffer_enough(self):
        today = date(2026, 12, 1)
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=date(2026, 12, 10),
            required_date=date(2026, 12, 25),
            today=today,
            buffer_threshold_days=5,
        )
        assert light == TrafficLight.GREEN.value


class TestKitRateHelpers:
    def test_physical_and_critical_rates(self):
        assert calc_physical_kit_rate(3, 4) == 0.75
        assert calc_critical_kit_rate(1, 2) == 0.5
        assert calc_physical_kit_rate(0, 0) == 1.0

    def test_latest_kit_and_stop_line(self):
        start = date(2026, 12, 20)
        latest = calc_latest_kit_date([date(2026, 12, 18), date(2026, 12, 25), None])
        assert latest == date(2026, 12, 25)
        assert calc_stop_line_delay_days(latest_kit_date=latest, start_date=start) == 5

    def test_station_summary(self):
        rows = [
            {
                "is_kitted": True,
                "is_critical": True,
                "is_long_lead": True,
                "eta": None,
                "traffic_light": "GREEN",
            },
            {
                "is_kitted": False,
                "is_critical": True,
                "is_long_lead": True,
                "eta": date(2026, 12, 30),
                "traffic_light": "RED",
            },
            {
                "is_kitted": True,
                "is_critical": False,
                "is_long_lead": False,
                "eta": None,
                "traffic_light": "GREEN",
            },
        ]
        summary = summarize_station_readiness(rows, start_date=date(2026, 12, 28))
        assert summary["physical_kit_rate"] == 0.6667
        assert summary["critical_kit_rate"] == 0.5
        assert summary["stop_line_delay_days"] == 2
        assert summary["traffic_light"] == "RED"

    def test_station_summary_accepts_iso_eta(self):
        rows = [
            {
                "is_kitted": False,
                "is_critical": True,
                "is_long_lead": True,
                "eta": "2026-12-30",
                "traffic_light": "RED",
            }
        ]
        summary = summarize_station_readiness(rows, start_date=date(2026, 12, 28))
        assert summary["latest_kit_date"] == "2026-12-30"
        assert summary["stop_line_delay_days"] == 2
        assert coerce_date("2026-12-30") == date(2026, 12, 30)
        assert calc_latest_kit_date(["2026-12-18", "2026-12-25"]) == date(2026, 12, 25)


class TestEarlyLockStatus:
    def test_ordered_and_delayed(self):
        today = date(2026, 12, 1)
        assert (
            early_lock_status_from_context(
                current="LOCKED",
                has_purchase_order=True,
                is_arrived=False,
                eta=date(2026, 12, 20),
                target_date=date(2026, 12, 25),
                today=today,
            )
            == "ORDERED"
        )
        assert (
            early_lock_status_from_context(
                current="ORDERED",
                has_purchase_order=True,
                is_arrived=False,
                eta=date(2026, 12, 28),
                target_date=date(2026, 12, 20),
                today=today,
            )
            == "DELAYED"
        )
        assert (
            early_lock_status_from_context(
                current="ORDERED",
                has_purchase_order=True,
                is_arrived=True,
                eta=date(2026, 12, 10),
                target_date=date(2026, 12, 20),
                today=today,
            )
            == "ARRIVED"
        )


class TestProjectTrafficLight:
    def test_red_dominates(self):
        assert determine_project_traffic_light(["GREEN", "RED", "YELLOW"]) == "RED"

    def test_yellow_when_no_red(self):
        assert determine_project_traffic_light(["GREEN", "YELLOW"]) == "YELLOW"

    def test_green_default(self):
        assert determine_project_traffic_light([]) == "GREEN"
        assert determine_project_traffic_light(["GREEN", "GREEN"]) == "GREEN"


@pytest.mark.unit
def test_servo_scenario_red_blocks_assembly():
    """一颗长交期伺服 ETA 晚于装配日 → 红灯。"""
    assembly_day = date(2026, 12, 28)
    servo_eta = assembly_day + timedelta(days=7)
    light = determine_item_traffic_light(
        is_kitted=False,
        has_purchase_order=True,
        eta=servo_eta,
        required_date=assembly_day,
        today=assembly_day - timedelta(days=3),
    )
    assert light == "RED"
    assert calculate_delay_days(eta=servo_eta, required_date=assembly_day) == 7
