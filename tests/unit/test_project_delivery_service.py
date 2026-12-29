# -*- coding: utf-8 -*-
"""
项目交付服务测试
"""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from app.schemas.project_delivery import (
    ProjectDeliveryScheduleCreate,
    ProjectDeliveryScheduleUpdate,
    ProjectDeliveryTaskCreate,
)


def _query_mock():
    """构造可链式调用的 Query Mock。"""
    query = MagicMock()
    query.filter.return_value = query
    query.order_by.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    query.count.return_value = 0
    query.first.return_value = None
    return query


class TestProjectDeliveryService:
    """项目交付服务测试"""

    def test_create_schedule(self):
        """测试创建交付计划"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        mock_db.query.return_value = _query_mock()
        service = ProjectDeliveryService(mock_db)

        schedule_in = ProjectDeliveryScheduleCreate(
            schedule_name="Test Schedule",
            project_id=1,
        )
        result = service.create_schedule(
            schedule_in=schedule_in,
            initiator_id=1,
            initiator_name="Tester",
        )
        assert result is not None
        assert result.schedule_name == "Test Schedule"

    def test_get_schedule(self):
        """测试获取交付计划"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        query = _query_mock()
        mock_schedule = MagicMock()
        mock_schedule.id = 1
        query.first.return_value = mock_schedule
        mock_db.query.return_value = query
        service = ProjectDeliveryService(mock_db)

        result = service.get_schedule(schedule_id=1)
        assert result is not None

    def test_get_schedule_not_found(self):
        """测试计划不存在"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        mock_db.query.return_value = _query_mock()
        service = ProjectDeliveryService(mock_db)

        result = service.get_schedule(schedule_id=999)
        assert result is None

    def test_list_schedules(self):
        """测试列出交付计划"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        mock_db.query.return_value = _query_mock()
        service = ProjectDeliveryService(mock_db)

        items, total = service.list_schedules(project_id=1)
        assert isinstance(items, list)
        assert isinstance(total, int)

    def test_update_schedule(self):
        """测试更新交付计划"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        query = _query_mock()
        mock_schedule = MagicMock()
        mock_schedule.id = 1
        mock_schedule.schedule_no = "PDS-2026-001"
        query.first.return_value = mock_schedule
        mock_db.query.return_value = query
        service = ProjectDeliveryService(mock_db)

        schedule_in = ProjectDeliveryScheduleUpdate(schedule_name="Updated Title")
        result = service.update_schedule(schedule_id=1, schedule_in=schedule_in)
        assert result is not None
        assert mock_schedule.schedule_name == "Updated Title"

    def test_confirm_schedule(self):
        """测试确认交付计划"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        query = _query_mock()
        mock_schedule = MagicMock()
        mock_schedule.id = 1
        mock_schedule.schedule_no = "PDS-2026-001"
        query.first.return_value = mock_schedule
        mock_db.query.return_value = query
        service = ProjectDeliveryService(mock_db)

        result = service.confirm_schedule(
            schedule_id=1,
            confirmed_by=1,
            confirmed_by_name="Tester",
        )
        assert result is not None
        assert mock_schedule.status == "CONFIRMED"

    def test_create_task(self):
        """测试创建任务"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        mock_db.query.return_value = _query_mock()
        service = ProjectDeliveryService(mock_db)

        task_in = ProjectDeliveryTaskCreate(
            schedule_id=1,
            task_type="SOFTWARE",
            task_name="Test Task",
            planned_start=date(2026, 1, 1),
            planned_end=date(2026, 1, 10),
            estimated_hours=Decimal("8"),
            assigned_engineer_id=1,
        )
        result = service.create_task(schedule_id=1, task_in=task_in)
        assert result is not None
        assert result.task_name == "Test Task"

    def test_get_gantt_data(self):
        """测试获取甘特图数据"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        query = _query_mock()
        mock_schedule = MagicMock()
        mock_schedule.id = 1
        mock_schedule.schedule_name = "Test"
        mock_schedule.version = "V1.0"
        query.first.return_value = mock_schedule
        mock_db.query.return_value = query
        service = ProjectDeliveryService(mock_db)

        result = service.get_gantt_data(schedule_id=1)
        assert isinstance(result, dict)

    def test_detect_conflicts(self):
        """测试检测冲突"""
        from app.services.project_delivery_service import ProjectDeliveryService

        mock_db = MagicMock()
        mock_db.query.return_value = _query_mock()
        service = ProjectDeliveryService(mock_db)

        result = service.detect_conflicts(schedule_id=1)
        assert isinstance(result, dict)
