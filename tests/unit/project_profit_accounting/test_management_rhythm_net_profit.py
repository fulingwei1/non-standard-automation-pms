# -*- coding: utf-8 -*-
"""管理节律财务指标不再将净利率等同于毛利率。"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.api.v1.endpoints.management_rhythm.integrations import get_financial_metrics


def test_net_profit_rate_uses_unified_service_not_gross_placeholder():
    db = MagicMock()
    user = SimpleNamespace(tenant_id=10)

    # cost / revenue / budget queries return scalars
    db.query.return_value.filter.return_value.scalar.return_value = 0
    db.query.return_value.filter.return_value = db.query.return_value
    db.query.return_value.scalar.return_value = 100

    with patch(
        "app.services.project_profit_accounting.company_financial_metrics"
    ) as metrics:
        metrics.return_value = {
            "revenue": 1000000.0,
            "cost": 600000.0,
            "profit": 400000.0,
            "net_profit": 280000.0,
            "gross_margin_rate": 40.0,
            "net_profit_rate": 28.0,
            "cash_flow": 280000.0,
        }
        result = get_financial_metrics(
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            db=db,
            current_user=user,
        )

    assert result["gross_margin_rate"] == 40.0
    assert result["net_profit_rate"] == 28.0
    assert result["gross_margin_rate"] != result["net_profit_rate"]
    assert result["net_profit"] == 280000.0
