# -*- coding: utf-8 -*-
"""ITGC 常量与告警计算单元测试。"""

from datetime import date, timedelta

from app.services.itgc_group_consolidation.constants import (
    EQ_CHECKLIST_ITEMS,
    ITGC_CONTROLS,
    compute_backup_alert,
)


def test_itgc_controls_cover_it_01_to_15():
    codes = [c for c, _ in ITGC_CONTROLS]
    assert codes == [f"IT-{i:02d}" for i in range(1, 16)]


def test_eq_checklist_cover_eq_01_to_08():
    codes = [c for c, _ in EQ_CHECKLIST_ITEMS]
    assert codes == [f"EQ-{i:02d}" for i in range(1, 9)]


def test_backup_alert_thresholds():
    today = date(2026, 6, 15)
    assert compute_backup_alert(None, None, today=today) == "RED"
    assert (
        compute_backup_alert(today - timedelta(days=100), today - timedelta(days=1), today)
        == "RED"
    )
    assert (
        compute_backup_alert(today - timedelta(days=80), today + timedelta(days=5), today)
        == "YELLOW"
    )
    assert (
        compute_backup_alert(today - timedelta(days=10), today + timedelta(days=60), today)
        == "GREEN"
    )
