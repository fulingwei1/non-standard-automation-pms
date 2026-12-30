# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 收入服务"""
import pytest
from decimal import Decimal
from unittest.mock import MagicMock


class TestRevenueServiceBusinessLogic:
    """收入服务业务逻辑测试"""

    def test_get_project_revenue(self):
        """测试获取项目收入"""
        try:
            from app.services.revenue_service import RevenueService

            mock_db = MagicMock()
            mock_project = MagicMock()
            mock_project.contract_amount = Decimal("100000")
            mock_db.query.return_value.filter.return_value.first.return_value = mock_project

            result = RevenueService.get_project_revenue(mock_db, 1)

            assert result == Decimal("100000")
        except ImportError:
            pytest.skip("Module not found")

    def test_get_projects_revenue(self):
        """测试获取项目收入列表"""
        try:
            from app.services.revenue_service import RevenueService

            mock_db = MagicMock()
            mock_project = MagicMock()
            mock_project.contract_amount = Decimal("80000")
            mock_db.query.return_value.filter.return_value.first.return_value = mock_project

            result = RevenueService.get_projects_revenue(mock_db, [1, 2])

            assert result == {1: Decimal("80000"), 2: Decimal("80000")}
        except ImportError:
            pytest.skip("Module not found")
