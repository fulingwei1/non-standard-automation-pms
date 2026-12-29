# -*- coding: utf-8 -*-
"""长交期齐套红绿灯判定引擎单元测试。"""

from datetime import date, timedelta

import pytest

from app.services.long_lead_kit.engine import (
    TrafficLight,
    calculate_buffer_days,
    calculate_delay_days,
    determine_item_traffic_light,
    determine_project_traffic_light,
    is_long_lead_material,
)


class TestIsLongLeadMaterial:
    def test_threshold_default_21(self):
        assert is_long_lead_material(21) is True
        assert is_long_lead_material(20) is False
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

    def test_red_when_overdue_no_eta(self):
        today = date(2026, 12, 15)
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=None,
            required_date=date(2026, 12, 10),
            today=today,
        )
        assert light == TrafficLight.RED.value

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

    def test_yellow_when_buffer_insufficient(self):
        today = date(2026, 12, 1)
        light = determine_item_traffic_light(
            is_kitted=False,
            has_purchase_order=True,
            eta=date(2026, 12, 18),
            required_date=date(2026, 12, 20),
            today=today,
            buffer_threshold_days=5,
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
