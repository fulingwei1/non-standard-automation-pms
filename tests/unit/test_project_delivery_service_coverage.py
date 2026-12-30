# -*- coding: utf-8 -*-
"""项目交付服务单元测试"""
from unittest.mock import Mock

from app.services.project_delivery_service import ProjectDeliveryService


class TestProjectDeliveryServiceInit:
    def test_init_with_db(self):
        mock_db = Mock()
        service = ProjectDeliveryService(mock_db)
        assert service.db == mock_db


class TestProjectDeliveryServiceMethods:
    def test_get_schedule_returns_query_result(self):
        mock_db = Mock()
        schedule = Mock()
        schedule.id = 9
        mock_db.query.return_value.filter.return_value.first.return_value = schedule

        service = ProjectDeliveryService(mock_db)
        result = service.get_schedule(9)

        assert result is schedule
        assert result.id == 9

    def test_get_schedule_missing_returns_none(self):
        mock_db = Mock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        service = ProjectDeliveryService(mock_db)
        assert service.get_schedule(404) is None
