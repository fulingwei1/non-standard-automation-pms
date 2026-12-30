# -*- coding: utf-8 -*-
"""批量深入业务逻辑测试 - 第四轮"""
from datetime import date
from unittest.mock import MagicMock

import pandas as pd
import pytest


class TestProjectServicesBatch4:
    """项目服务测试"""

    def test_project_evaluation(self):
        """测试项目评估服务"""
        from app.services.project_evaluation_service import ProjectEvaluationService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        service = ProjectEvaluationService(mock_db)
        weights = service.get_dimension_weights()
        assert weights == ProjectEvaluationService.DEFAULT_WEIGHTS

    def test_project_change_requests(self):
        """测试项目变更请求"""
        from app.services.project_change_requests.service import ProjectChangeRequestsService

        mock_db = MagicMock()
        service = ProjectChangeRequestsService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "get_change_request")

    def test_hr_profile_import(self):
        """测试HR档案导入"""
        from app.services.hr_profile_import_service import clean_str, validate_required_columns
        from fastapi import HTTPException

        assert clean_str("  张三\n") == "张三"
        try:
            validate_required_columns(pd.DataFrame({"工号": ["E1"]}))
            raised = False
        except HTTPException as exc:
            raised = True
            assert exc.status_code == 400
        assert raised is True

    def test_workstation_allocation(self):
        """测试工作站分配"""
        from app.services.resource_allocation_service.workstation import (
            check_workstation_availability,
        )

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        available, reason = check_workstation_availability(
            mock_db, workstation_id=1, start_date=date(2026, 3, 1), end_date=date(2026, 3, 2)
        )
        assert available is False
        assert reason

    def test_alert_creator(self):
        """测试告警创建器"""
        from app.services.alert.rule_engine.alert_creator import AlertCreator

        mock_db = MagicMock()
        creator = AlertCreator(mock_db)
        assert creator.db is mock_db
        assert creator.level_priority("CRITICAL") == 3

    def test_milestone_handler(self):
        """测试里程碑处理器"""
        from app.services.status_handlers.milestone_handler import MilestoneStatusHandler

        result = MilestoneStatusHandler.handle_milestone_completed(
            MagicMock(), MagicMock(), from_status="IN_PROGRESS", to_status="PENDING"
        )
        assert result is None

    def test_report_service(self):
        """测试报表服务"""
        from app.services.report_service import ReportService

        mock_db = MagicMock()
        query = mock_db.query.return_value
        query.filter.return_value.all.return_value = []
        templates = ReportService.get_active_monthly_templates(mock_db)
        assert templates == []

    def test_ecn_template(self):
        """测试ECN模板"""
        from app.modules.ecn.services.knowledge.template import recommend_solutions

        service = MagicMock()
        service.db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="不存在"):
            recommend_solutions(service, ecn_id=1, top_n=3)


class TestCoreModulesBatch4:
    """核心模块测试"""

    def test_state_machine_notifications(self):
        """测试状态机通知"""
        from app.core.state_machine.notifications import StateMachineNotifier

        notifier = StateMachineNotifier()
        entity = MagicMock()
        entity.created_by = 3
        entity.creator_id = 3
        recipients = notifier.resolve_notification_recipients(entity, ["creator"])
        assert isinstance(recipients, list)
        assert len(recipients) >= 1

    def test_api_material_requisitions(self):
        """测试物料申请API"""
        from app.api.v1.endpoints.production.material_requisitions import (
            read_material_requisitions,
            router,
        )

        assert router is not None
        assert callable(read_material_requisitions)

    def test_project_review_comparison(self):
        """测试项目评审对比"""
        from app.api.v1.endpoints.project_review.comparison import compare_with_history, router

        assert router is not None
        assert callable(compare_with_history)
