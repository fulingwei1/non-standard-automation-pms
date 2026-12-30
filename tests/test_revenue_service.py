# -*- coding: utf-8 -*-
"""
营业收入服务测试
"""

import pytest
from decimal import Decimal
from unittest.mock import MagicMock


class TestRevenueService:
    """营业收入服务测试"""

    @pytest.fixture
    def mock_db(self):
        """模拟数据库会话"""
        return MagicMock()

    def test_get_project_revenue_contract(self, mock_db):
        """测试获取合同金额"""
        from app.services.revenue_service import RevenueService

        mock_project = MagicMock()
        mock_project.contract_amount = 100000
        mock_db.query.return_value.filter.return_value.first.return_value = mock_project

        result = RevenueService.get_project_revenue(mock_db, 1, "CONTRACT")

        assert result == Decimal("100000")

    def test_get_project_revenue_no_project(self, mock_db):
        """测试项目不存在时返回0"""
        from app.services.revenue_service import RevenueService

        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = RevenueService.get_project_revenue(mock_db, 999, "CONTRACT")

        assert result == Decimal("0")

    def test_get_project_revenue_invoiced(self, mock_db):
        """测试获取已开票金额"""
        from app.models.project import Project
        from app.models.sales import Invoice
        from app.services.revenue_service import RevenueService

        mock_project = MagicMock()
        mock_project.contract_amount = 100000
        mock_invoice = MagicMock()
        mock_invoice.total_amount = Decimal("50000")
        mock_invoice.amount = Decimal("50000")

        def query_side_effect(model):
            query = MagicMock()
            query.filter.return_value = query
            if model is Project:
                query.first.return_value = mock_project
            elif model is Invoice:
                query.all.return_value = [mock_invoice]
            return query

        mock_db.query.side_effect = query_side_effect

        result = RevenueService.get_project_revenue(mock_db, 1, "INVOICED")

        assert result == Decimal("50000")

    def test_get_project_revenue_received(self, mock_db):
        """测试获取已收款金额"""
        from app.models.project import Project, ProjectPaymentPlan
        from app.models.sales import Invoice
        from app.services.revenue_service import RevenueService

        mock_project = MagicMock()
        mock_project.contract_amount = 100000
        mock_invoice = MagicMock()
        mock_invoice.paid_amount = Decimal("30000")
        mock_plan = MagicMock()
        mock_plan.actual_amount = Decimal("20000")

        def query_side_effect(model):
            query = MagicMock()
            query.filter.return_value = query
            if model is Project:
                query.first.return_value = mock_project
            elif model is Invoice:
                query.all.return_value = [mock_invoice]
            elif model is ProjectPaymentPlan:
                query.all.return_value = [mock_plan]
            return query

        mock_db.query.side_effect = query_side_effect

        result = RevenueService.get_project_revenue(mock_db, 1, "RECEIVED")

        assert result == Decimal("30000")


class TestRevenueAggregation:
    """营业收入聚合测试"""

    @pytest.fixture
    def mock_db(self):
        """模拟数据库会话"""
        return MagicMock()

    def test_get_total_revenue_by_customer(self, mock_db):
        """现行服务按项目列表汇总合同收入"""
        from app.services.revenue_service import RevenueService

        projects = []
        for i in range(3):
            proj = MagicMock()
            proj.id = i + 1
            proj.contract_amount = 10000 * (i + 1)
            projects.append(proj)

        mock_db.query.return_value.filter.return_value.first.side_effect = projects

        result = RevenueService.get_total_revenue(mock_db, [1, 2, 3], "CONTRACT")

        assert result == Decimal("60000")

    def test_get_revenue_by_period(self, mock_db):
        """现行服务按项目列表汇总指定收入类型"""
        from app.services.revenue_service import RevenueService

        projects = []
        for i in range(2):
            proj = MagicMock()
            proj.id = i + 1
            proj.contract_amount = 50000
            projects.append(proj)

        mock_db.query.return_value.filter.return_value.first.side_effect = projects

        result = RevenueService.get_total_revenue(mock_db, [1, 2], "CONTRACT")

        assert result == Decimal("100000")
