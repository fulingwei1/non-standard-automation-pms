# -*- coding: utf-8 -*-
"""供应商绩效引擎纯函数单测。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.supplier_performance.engine import (
    assign_grade,
    build_leaderboard_buckets,
    cert_expiry_status,
    compute_iqc_metrics,
    compute_otd_metrics,
    compute_overall_score,
    compute_price_score,
    compute_response_score,
    detect_concentration_alerts,
    detect_price_anomalies,
)


@pytest.mark.unit
def test_otd_and_iqc_rates():
    otd = compute_otd_metrics(on_time_orders=8, late_orders=2, delay_days_sum=10)
    assert otd["total_orders"] == 10
    assert otd["otd_rate"] == Decimal("80.0000")
    assert otd["avg_delay_days"] == Decimal("5.00")

    iqc = compute_iqc_metrics(
        qualified_qty=95, rejected_qty=5, claim_count=2, rework_count=1
    )
    assert iqc["iqc_pass_rate"] == Decimal("95.0000")
    assert iqc["claim_count"] == 2


@pytest.mark.unit
def test_overall_score_and_abcd_grades():
    score = compute_overall_score(
        otd_rate=100,
        iqc_pass_rate=100,
        price_score=100,
        response_score=100,
    )
    assert score == Decimal("100.00")
    assert assign_grade(score) == "A"
    assert assign_grade(80) == "B"
    assert assign_grade(60) == "C"
    assert assign_grade(40) == "D"
    # None 阈值应回退默认，而非当成 0
    assert assign_grade(90, grade_a_min=None, grade_b_min=None, grade_c_min=None) == "A"


@pytest.mark.unit
def test_price_and_response_scoring():
    assert compute_price_score(
        supplier_avg_unit_price=80, market_avg_unit_price=100
    ) == Decimal("100.00")
    assert compute_price_score(
        supplier_avg_unit_price=140, market_avg_unit_price=100
    ) == Decimal("30.00")
    assert compute_response_score(avg_response_hours=4) == Decimal("100.00")
    assert compute_response_score(avg_response_hours=100) == Decimal("40.00")


@pytest.mark.unit
def test_concentration_redlines():
    amounts = [
        (1, Decimal("400")),
        (2, Decimal("200")),
        (3, Decimal("150")),
        (4, Decimal("100")),
        (5, Decimal("100")),
        (6, Decimal("50")),
    ]
    result = detect_concentration_alerts(
        amounts, single_redline_pct=30, top5_redline_pct=70
    )
    assert result["total_amount"] == Decimal("1000")
    assert result["rows"][0]["single_over_redline"] is True
    assert result["top5_over_redline"] is True
    assert "TOP5_OVER_REDLINE" in result["alerts"]
    assert result["top5_share_pct"] == Decimal("95.0000")


@pytest.mark.unit
def test_price_anomaly_detection():
    items = [
        {"material_id": 1, "vendor_id": 10, "unit_price": 100},
        {"material_id": 1, "vendor_id": 11, "unit_price": 150},
        {"material_id": 2, "vendor_id": 10, "unit_price": 20},
        {"material_id": 2, "vendor_id": 12, "unit_price": 21},
    ]
    anomalies = detect_price_anomalies(items, anomaly_ratio=1.3)
    assert len(anomalies) == 1
    assert anomalies[0]["material_key"] == 1
    assert anomalies[0]["ratio"] == Decimal("1.5000")


@pytest.mark.unit
def test_cert_expiry_and_leaderboard_buckets():
    today = date(2026, 6, 1)
    assert cert_expiry_status(today - timedelta(days=1), today=today) == "EXPIRED"
    assert cert_expiry_status(today + timedelta(days=10), today=today, warn_days=30) == "WARN"
    assert cert_expiry_status(today + timedelta(days=60), today=today, warn_days=30) == "OK"
    assert cert_expiry_status(None, today=today) == "UNKNOWN"

    buckets = build_leaderboard_buckets(
        [
            {"vendor_id": 1, "grade": "A", "overall_score": 90},
            {"vendor_id": 2, "grade": "B", "overall_score": 75},
            {"vendor_id": 3, "grade": "D", "overall_score": 40},
        ]
    )
    assert len(buckets["red_list"]) == 1
    assert len(buckets["black_list"]) == 1
    assert buckets["red_list"][0]["vendor_id"] == 1
