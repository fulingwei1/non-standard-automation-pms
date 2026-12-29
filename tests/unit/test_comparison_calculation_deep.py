# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 对比计算服务"""
from unittest.mock import MagicMock, patch

from app.services.comparison_calculation_service import ComparisonCalculationService


def _metric_result(value):
    return {"value": value, "unit": "", "format_type": "NUMBER"}


class TestComparisonCalculationServiceBusinessLogic:
    """对比计算服务业务逻辑测试"""

    def test_calculate_mom_comparison(self):
        service = ComparisonCalculationService(MagicMock())
        with patch.object(
            service.metric_service,
            "calculate_metric",
            side_effect=[_metric_result(120), _metric_result(100)],
        ):
            result = service.calculate_mom_comparison("revenue", 2026, 12)
        assert result["current_value"] == 120
        assert result["previous_value"] == 100

    def test_calculate_yoy_comparison(self):
        service = ComparisonCalculationService(MagicMock())
        with patch.object(
            service.metric_service,
            "calculate_metric",
            side_effect=[_metric_result(120), _metric_result(80)],
        ):
            result = service.calculate_yoy_comparison("revenue", 2026, 12)
        assert result["is_increase"] is True

    def test_calculate_annual_yoy_comparison(self):
        service = ComparisonCalculationService(MagicMock())
        with patch.object(
            service.metric_service,
            "calculate_metric",
            side_effect=[_metric_result(200), _metric_result(150)],
        ):
            result = service.calculate_annual_yoy_comparison("revenue", 2026)
        assert result is not None

    def test_calculate_comparisons_batch(self):
        mock_db = MagicMock()
        metric_def = MagicMock()
        metric_def.metric_name = "收入"
        metric_def.support_mom = True
        metric_def.support_yoy = True
        mock_db.query.return_value.filter.return_value.first.return_value = metric_def
        service = ComparisonCalculationService(mock_db)
        with patch.object(
            service,
            "calculate_mom_comparison",
            return_value={"change_rate": 1},
        ), patch.object(
            service,
            "calculate_yoy_comparison",
            return_value={"change_rate": 2},
        ):
            result = service.calculate_comparisons_batch(["revenue"], 2026, 12)
        assert "revenue" in result
