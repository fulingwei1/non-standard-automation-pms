# -*- coding: utf-8 -*-
"""
Tests for kit_rate_statistics_service
"""

from datetime import date
from unittest.mock import MagicMock, patch

from app.services.kit_rate_statistics_service import (
    calculate_date_range,
    calculate_project_kit_statistics,
    calculate_summary_statistics,
)


class TestKitRateStatistics:
    """现行齐套率统计服务。"""

    def test_calculate_date_range_uses_month_bounds(self):
        start, end = calculate_date_range(date(2026, 12, 29))
        assert start == date(2026, 12, 1)
        assert end == date(2026, 12, 31)

    def test_calculate_project_kit_statistics(self):
        db = MagicMock()
        project = MagicMock()
        project.id = 7
        project.project_name = "齐套项目"
        project.project_code = "PJ261229001"

        with patch(
            "app.services.kit_rate_statistics_service.get_project_bom_items",
            return_value=[],
        ), patch(
            "app.services.kit_rate_statistics_service.KitRateService"
        ) as mock_svc_cls:
            mock_svc_cls.return_value.calculate_kit_rate.return_value = {
                "kit_rate": 80.0,
                "total_items": 10,
                "fulfilled_items": 8,
                "shortage_items": 2,
                "in_transit_items": 1,
                "kit_status": "partial",
            }
            result = calculate_project_kit_statistics(db, project)

        assert result["project_id"] == 7
        assert result["kit_rate"] == 80.0
        assert result["shortage_items"] == 2
        assert result["kit_status"] == "partial"

    def test_calculate_summary_statistics(self):
        summary = calculate_summary_statistics(
            [{"kit_rate": 50.0}, {"kit_rate": 100.0}],
            "project",
        )
        assert summary["avg_kit_rate"] == 75.0
        assert summary["max_kit_rate"] == 100.0
        assert summary["min_kit_rate"] == 50.0
        assert summary["total_count"] == 2
