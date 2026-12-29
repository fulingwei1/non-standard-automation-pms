# -*- coding: utf-8 -*-
"""账龄分档与质保金提醒单测。"""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.cashflow_risk.aging_collection import resolve_aging_bucket
from app.services.cashflow_risk.warranty_reminder import add_months, list_upcoming_warranty


@pytest.mark.parametrize(
    "days,bucket",
    [
        (0, "NOT_DUE"),
        (1, "D1_30"),
        (30, "D1_30"),
        (31, "D31_60"),
        (60, "D31_60"),
        (61, "D61_90"),
        (90, "D61_90"),
        (91, "D90_PLUS"),
        (200, "D90_PLUS"),
    ],
)
def test_aging_buckets(days, bucket):
    assert resolve_aging_bucket(days) == bucket


def test_add_months_end_of_month():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 12, 15), 2) == date(2027, 2, 15)


def test_upcoming_warranty_within_30_days(db_session):
    as_of = date(2026, 12, 1)
    plan = SimpleNamespace(
        id=1,
        tenant_id=1,
        project_id=10,
        contract_id=None,
        payment_name="质保金",
        payment_type="WARRANTY",
        planned_date=as_of + timedelta(days=20),
        planned_amount=Decimal("50000"),
        actual_amount=Decimal("0"),
        status="PENDING",
    )
    cfg = SimpleNamespace(
        warranty_remind_days=30,
        annual_capital_cost_rate=Decimal("6"),
        net_margin_redline=Decimal("15"),
        enable_special_ship=True,
    )

    mock_q = MagicMock()
    mock_q.filter.return_value = mock_q
    mock_q.all.return_value = [plan]

    with patch(
        "app.services.cashflow_risk.warranty_reminder.get_or_create_config",
        return_value=cfg,
    ):
        with patch.object(db_session, "query", return_value=mock_q):
            data = list_upcoming_warranty(db_session, 1, as_of=as_of, remind_days=30)

    assert data["total_count"] == 1
    assert data["items"][0]["status"] == "UPCOMING"
    assert data["items"][0]["outstanding"] == 50000.0


def test_overdue_warranty_included(db_session):
    as_of = date(2026, 12, 1)
    plan = SimpleNamespace(
        id=2,
        tenant_id=1,
        project_id=10,
        contract_id=None,
        payment_name="质保金",
        payment_type="WARRANTY",
        planned_date=as_of - timedelta(days=5),
        planned_amount=Decimal("10000"),
        actual_amount=Decimal("0"),
        status="PENDING",
    )
    cfg = SimpleNamespace(warranty_remind_days=30)

    mock_q = MagicMock()
    mock_q.filter.return_value = mock_q
    mock_q.all.return_value = [plan]

    with patch(
        "app.services.cashflow_risk.warranty_reminder.get_or_create_config",
        return_value=cfg,
    ):
        with patch.object(db_session, "query", return_value=mock_q):
            data = list_upcoming_warranty(db_session, 1, as_of=as_of)

    assert data["total_count"] == 1
    assert data["items"][0]["status"] == "OVERDUE"
