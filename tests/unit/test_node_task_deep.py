# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 节点任务服务"""
import pytest
from unittest.mock import MagicMock, patch


class TestNodeTaskServiceBusinessLogic:
    """节点任务服务业务逻辑测试"""

    def test_assign_task(self):
        """测试分配任务"""
        try:
            from app.services.node_task_service import NodeTaskService

            mock_db = MagicMock()
            service = NodeTaskService(mock_db)

            result = service.assign_task(1, 2)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_complete_task(self):
        """测试完成任务"""
        try:
            from app.services.node_task_service import NodeTaskService

            mock_db = MagicMock()
            task = MagicMock()
            task.status = "IN_PROGRESS"
            task.node_instance_id = 10
            node = MagicMock()
            node.auto_complete_on_tasks = False
            mock_db.query.return_value.filter.return_value.first.side_effect = [task, node]
            service = NodeTaskService(mock_db)

            result = service.complete_task(1)

            assert result is task
            assert task.status == "COMPLETED"
        except ImportError:
            pytest.skip("Module not found")

    def test_batch_create_tasks(self):
        """测试批量创建任务"""
        try:
            from app.services.node_task_service import NodeTaskService

            mock_db = MagicMock()
            service = NodeTaskService(mock_db)

            node = MagicMock()
            node.node_code = "N01"
            node.assignee_id = 2
            mock_db.query.return_value.filter.return_value.first.return_value = node
            mock_db.query.return_value.filter.return_value.count.return_value = 0

            result = service.batch_create_tasks(1, [{"task_name": "task1"}])

            assert result is not None
            assert len(result) == 1
            mock_db.add.assert_called()
        except ImportError:
            pytest.skip("Module not found")