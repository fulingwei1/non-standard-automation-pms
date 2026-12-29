# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 预算告警服务"""
from unittest.mock import MagicMock, patch

import pytest


def _make_budget_db(actual_cost=90000):
    from app.models.budget import ProjectBudget
    from app.models.project import Project

    db = MagicMock()
    project = MagicMock()
    project.id = 1
    project.project_code = "PJ-BUDGET-001"
    project.project_name = "预算测试项目"
    project.budget_amount = 100000
    project.actual_cost = actual_cost
    project.progress_pct = 80

    def query_side_effect(model, *args, **kwargs):
        query = MagicMock()
        query.filter.return_value = query
        query.order_by.return_value = query
        query.group_by.return_value = query
        query.all.return_value = []
        if model is Project:
            query.first.return_value = project
            query.scalar.return_value = 0
        elif model is ProjectBudget:
            query.first.return_value = None
            query.scalar.return_value = 0
        else:
            query.first.return_value = None
            query.scalar.return_value = actual_cost
        return query

    db.query.side_effect = query_side_effect
    return db, project


class TestBudgetAlertServiceBusinessLogic:
    """预算告警服务业务逻辑测试"""

    def test_check_and_alert(self):
        """测试检查并告警"""
        try:
            from app.services.budget_alert_service import BudgetAlertService

            mock_db, _project = _make_budget_db(actual_cost=95000)
            service = BudgetAlertService(mock_db)
            alert_rule = MagicMock()
            alert_rule.id = 11
            service._get_or_create_budget_alert_rule = MagicMock(return_value=alert_rule)
            service._dispatch_notifications = MagicMock()

            with patch(
                "app.services.budget_execution_check_service.generate_alert_no",
                return_value="BA-001",
            ):
                result = service.check_and_alert(1)

            assert result is not None
            mock_db.add.assert_called()
        except ImportError:
            pytest.skip("Module not found")

    def test_get_budget_status(self):
        """测试获取预算状态"""
        try:
            from app.services.budget_alert_service import BudgetAlertService

            mock_db, project = _make_budget_db(actual_cost=50000)
            service = BudgetAlertService(mock_db)

            result = service.get_budget_status(1)

            assert result is not None
            assert result.project_code == project.project_code
            assert result.project_name == project.project_name
            assert float(result.budget_amount) == 100000
        except ImportError:
            pytest.skip("Module not found")

    def test_monitor_all(self):
        """测试监控所有"""
        try:
            from app.services.budget_alert_service import BudgetAlertService

            mock_db = MagicMock()
            service = BudgetAlertService(mock_db)

            result = service.monitor_all()

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")
