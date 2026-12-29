# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 调试问题同步服务"""
import pytest
from unittest.mock import MagicMock


class TestDebugIssueSyncServiceBusinessLogic:
    """调试问题同步服务业务逻辑测试"""

    def test_sync_issue(self):
        """测试同步问题"""
        try:
            from app.services.debug_issue_sync_service import DebugIssueSyncService

            mock_db = MagicMock()
            mock_db.query.return_value.filter.return_value.first.return_value = None
            service = DebugIssueSyncService(mock_db)

            result = service.sync_issue(1)

            assert result is not None
            assert result["synced"] is False
            assert result["error"] == "问题不存在"
        except ImportError:
            pytest.skip("Module not found")

    def test_get_sync_status(self):
        """现行服务无独立 get_sync_status，改为验证 sync_issue 返回结构"""
        try:
            from app.services.debug_issue_sync_service import DebugIssueSyncService

            mock_db = MagicMock()
            mock_issue = MagicMock()
            mock_issue.id = 1
            mock_issue.category = "OTHER"
            mock_issue.issue_type = "DEFECT"
            mock_db.query.return_value.filter.return_value.first.return_value = mock_issue

            service = DebugIssueSyncService(mock_db)
            result = service.sync_issue(1)

            assert result["issue_id"] == 1
            assert result["synced"] is False
            assert "type" in result
            assert "record_id" in result
        except ImportError:
            pytest.skip("Module not found")

    def test_retry_failed_sync(self):
        """现行服务通过 force_update 重试同步"""
        try:
            from app.services.debug_issue_sync_service import DebugIssueSyncService

            mock_db = MagicMock()
            mock_issue = MagicMock()
            mock_issue.id = 1
            mock_issue.category = "PROJECT"
            mock_issue.issue_type = "DEFECT"
            mock_issue.issue_no = "ISS001"
            mock_issue.description = "调试缺陷"
            mock_issue.severity = "HIGH"
            mock_issue.report_date = None
            mock_issue.resolved_at = None
            mock_issue.solution = None
            mock_issue.status = "OPEN"
            mock_issue.project_id = 10
            mock_issue.assignee_id = 2
            mock_issue.reporter_id = 1
            mock_issue.root_cause = None

            existing = MagicMock()
            existing.id = 88

            def query_side_effect(model):
                query = MagicMock()
                query.filter.return_value = query
                name = getattr(model, "__name__", "")
                if name == "Issue":
                    query.first.return_value = mock_issue
                else:
                    query.first.return_value = existing
                return query

            mock_db.query.side_effect = query_side_effect
            service = DebugIssueSyncService(mock_db)

            result = service.sync_issue(1, force_update=True)

            assert result["synced"] is True
            assert result["type"] == "mechanical_debug"
            assert result["record_id"] == 88
        except ImportError:
            pytest.skip("Module not found")

    def test_batch_sync(self):
        """现行服务通过 sync_all_project_issues 批量同步"""
        try:
            from app.services.debug_issue_sync_service import DebugIssueSyncService

            mock_db = MagicMock()
            mock_issue = MagicMock()
            mock_issue.id = 1
            mock_issue.issue_no = "ISS001"
            mock_issue.category = "PROJECT"
            mock_issue.issue_type = "BUG"
            mock_issue.title = "测试缺陷"
            mock_issue.description = "描述"
            mock_issue.severity = "MEDIUM"
            mock_issue.tags = None
            mock_issue.report_date = None
            mock_issue.resolved_at = None
            mock_issue.solution = None
            mock_issue.status = "OPEN"
            mock_issue.project_id = 10
            mock_issue.assignee_id = 2
            mock_issue.reporter_id = 1

            query = MagicMock()
            query.filter.return_value = query
            query.all.return_value = [mock_issue]
            query.first.return_value = None
            mock_db.query.return_value = query

            service = DebugIssueSyncService(mock_db)
            result = service.sync_all_project_issues()

            assert result is not None
            assert result["total_issues"] == 1
            assert "synced_count" in result
        except ImportError:
            pytest.skip("Module not found")
