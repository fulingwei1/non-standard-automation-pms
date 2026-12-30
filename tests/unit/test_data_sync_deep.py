# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 数据同步服务"""
from unittest.mock import MagicMock

from app.services.data_sync_service import DataSyncService


class TestDataSyncServiceBusinessLogic:
    """数据同步服务业务逻辑测试"""

    def test_sync_contract_to_project_missing_contract(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = DataSyncService(mock_db)
        result = service.sync_contract_to_project(1)
        assert result["success"] is False

    def test_get_sync_status_missing_project(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = DataSyncService(mock_db)
        result = service.get_sync_status(project_id=1)
        assert result["success"] is False

    def test_sync_project_to_contract_missing_project(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = DataSyncService(mock_db)
        result = service.sync_project_to_contract(1)
        assert result["success"] is False

    def test_sync_customer_to_projects(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.query.return_value.filter.return_value.all.return_value = []
        service = DataSyncService(mock_db)
        result = service.sync_customer_to_projects(1)
        assert isinstance(result, dict)


class TestDataSyncValidation:
    """验证测试"""

    def test_sync_status_without_ids(self):
        mock_db = MagicMock()
        service = DataSyncService(mock_db)
        result = service.get_sync_status()
        assert isinstance(result, dict)
