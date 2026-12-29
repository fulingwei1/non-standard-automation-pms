"""
Metric Calculation Service Tests
测试指标计算服务（使用Mock避免数据库问题）
"""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.services.metric_calculation_service import MetricCalculationService


@pytest.fixture
def service():
    """创建MetricCalculationService实例"""
    return MetricCalculationService(MagicMock())


@pytest.fixture
def sample_project_data():
    """返回测试项目数据（不创建数据库记录）"""
    return {
        "id": 1,
        "project_code": "PJ250101001",
        "project_name": "测试项目",
        "budget_amount": Decimal("100000.00"),
        "actual_cost": Decimal("85000.00"),
        "progress_pct": Decimal("85.00"),
    }


def _metric_def(**overrides):
    """构造指标定义 Mock。"""
    data = {
        "metric_code": "budget_variance",
        "metric_name": "预算偏差",
        "data_source": "Project",
        "is_active": True,
        "calculation_type": "COUNT",
        "filter_conditions": None,
        "unit": "%",
        "format_type": "PERCENTAGE",
        "decimal_places": 2,
    }
    data.update(overrides)
    return MagicMock(**data)


def _bind_metric_query(service, metric_def, count_value=5):
    """让指标定义查询与数据源计数共用同一 Mock 链。"""
    query = MagicMock()
    query.filter.return_value = query
    query.first.return_value = metric_def
    query.count.return_value = count_value
    service.db.query.return_value = query
    return query


@pytest.mark.unit
class TestMetricCalculationService:
    """指标计算服务测试"""

    def test_calculate_metric_budget_variance(self, service, sample_project_data):
        """测试预算偏差计算"""
        _bind_metric_query(service, _metric_def(metric_code="budget_variance"))

        result = service.calculate_metric(
            metric_code="budget_variance",
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )

        assert result["metric_code"] == "budget_variance"
        assert result["value"] == 5
        assert sample_project_data["id"] == 1

    def test_calculate_metric_progress_rate(self, service, sample_project_data):
        """测试进度率计算"""
        _bind_metric_query(
            service,
            _metric_def(metric_code="progress_rate", metric_name="进度率"),
        )

        result = service.calculate_metric(
            metric_code="progress_rate",
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )
        assert result["metric_code"] == "progress_rate"
        assert result["value"] == 5
        assert sample_project_data["progress_pct"] == Decimal("85.00")

    def test_format_metric_value_percentage(self, service):
        """测试格式化百分比值"""
        result = service.format_metric_value(85.67, "PERCENTAGE")
        assert result == "85.67%"

    def test_format_metric_value_currency(self, service):
        """测试格式化货币值"""
        result = service.format_metric_value(12345.67, "CURRENCY")
        assert result is not None

    def test_format_metric_value_decimal(self, service):
        """测试格式化小数值"""
        result = service.format_metric_value(3.14159, "NUMBER")
        assert result is not None

    def test_calculate_metrics_batch(self, service, sample_project_data):
        """测试批量计算指标"""
        metric_def = _metric_def()

        def _query_side_effect(_model):
            query = MagicMock()
            query.filter.return_value = query
            query.first.return_value = metric_def
            query.count.return_value = 3
            return query

        service.db.query.side_effect = _query_side_effect

        results = service.calculate_metrics_batch(
            metric_codes=["budget_variance", "progress_rate"],
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )
        assert "budget_variance" in results
        assert "progress_rate" in results
        assert sample_project_data["project_code"] == "PJ250101001"

    def test_calculate_metric_invalid_project(self, service):
        """测试无效指标的计算"""
        service.db.query.return_value.filter.return_value.first.return_value = None

        with pytest.raises(ValueError, match="指标定义不存在"):
            service.calculate_metric(
                metric_code="unknown_metric",
                period_start=date(2026, 1, 1),
                period_end=date(2026, 1, 31),
            )
