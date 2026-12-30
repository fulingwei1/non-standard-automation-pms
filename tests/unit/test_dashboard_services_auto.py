# -*- coding: utf-8 -*-
"""Dashboard 现行服务与适配器冒烟测试。"""

from unittest.mock import MagicMock

from app.services.dashboard.adapters.executive_view import ExecutiveViewDashboardAdapter
from app.services.dashboard.adapters.member_view import MemberViewDashboardAdapter
from app.services.dashboard.adapters.pm_view import PmViewDashboardAdapter
from app.services.dashboard.adapters.pmo import PmoDashboardAdapter
from app.services.dashboard.adapters.presales import PresalesDashboardAdapter
from app.services.dashboard.adapters.production import ProductionDashboardAdapter
from app.services.dashboard.adapters.shortage import ShortageDashboardAdapter
from app.services.dashboard.adapters.strategy import StrategyDashboardAdapter
from app.services.dashboard.base import BaseDashboardService
from app.services.dashboard.dashboard_adapter import DashboardAdapter


class TestDashboardService:
    def test_get_dashboard_data(self):
        mock_db = MagicMock()
        service = BaseDashboardService(mock_db)
        assert service.db == mock_db


class TestDashboardAdapterBase:
    def test_adapter_init(self):
        adapter = PmViewDashboardAdapter(MagicMock(), MagicMock())
        assert isinstance(adapter, DashboardAdapter)


class TestDashboardPMView:
    def test_get_pm_view(self):
        adapter = PmViewDashboardAdapter(MagicMock(), MagicMock())
        assert adapter.db is not None


class TestDashboardExecutiveView:
    def test_get_executive_view(self):
        adapter = ExecutiveViewDashboardAdapter(MagicMock(), MagicMock())
        assert hasattr(adapter, "db")


class TestDashboardPMOView:
    def test_pmo_adapter_init(self):
        adapter = PmoDashboardAdapter(MagicMock(), MagicMock())
        assert adapter is not None


class TestDashboardPresalesView:
    def test_get_presales_view(self):
        adapter = PresalesDashboardAdapter(MagicMock(), MagicMock())
        assert adapter is not None


class TestDashboardProductionView:
    def test_production_adapter_init(self):
        adapter = ProductionDashboardAdapter(MagicMock(), MagicMock())
        assert adapter is not None


class TestDashboardStrategyView:
    def test_get_strategy_view(self):
        adapter = StrategyDashboardAdapter(MagicMock(), MagicMock())
        assert hasattr(adapter, "db")


class TestDashboardShortageView:
    def test_shortage_adapter_init(self):
        adapter = ShortageDashboardAdapter(MagicMock(), MagicMock())
        assert adapter is not None


class TestDashboardMemberView:
    def test_get_member_view(self):
        adapter = MemberViewDashboardAdapter(MagicMock(), MagicMock())
        assert adapter is not None
