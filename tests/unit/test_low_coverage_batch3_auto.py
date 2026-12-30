# -*- coding: utf-8 -*-
"""批量深入业务逻辑测试 - 第三轮"""
from unittest.mock import MagicMock


class TestLowCoverageServicesBatch3:
    """低覆盖率服务测试"""

    def test_acceptance_report_utils(self):
        """测试验收报表工具"""
        from app.services.acceptance.report_utils import get_report_version

        mock_db = MagicMock()
        existing = MagicMock()
        existing.version = 2
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            existing
        )
        assert get_report_version(mock_db, order_id=1, report_type="SAT") == 3

    def test_acceptance_approval_service(self):
        """测试验收审批服务"""
        from app.services.acceptance_approval.service import AcceptanceApprovalService

        mock_db = MagicMock()
        service = AcceptanceApprovalService(mock_db)
        assert service.db is mock_db

    def test_acceptance_completion_service(self):
        """测试验收完成服务"""
        from fastapi import HTTPException

        from app.services.acceptance_completion_service import validate_required_check_items

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 2
        try:
            validate_required_check_items(mock_db, order_id=1)
            raised = False
        except HTTPException as exc:
            raised = True
            assert exc.status_code == 400
        assert raised is True

    def test_account_lockout_service(self):
        """测试账户锁定服务"""
        from unittest.mock import patch

        from app.services.account_lockout_service import AccountLockoutService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        with patch("app.services.account_lockout_service.get_redis_client", return_value=None):
            result = AccountLockoutService.check_lockout("nobody", mock_db)
        assert result["locked"] is False
        assert "remaining_attempts" in result

    def test_advantage_product_import(self):
        """测试优势产品导入"""
        from app.services.advantage_product_import_service import parse_product_from_cell

        code, name = parse_product_from_cell("普通产品", "KC2700", 2, 3)
        assert name == "普通产品"
        assert code == "KC2700_2"

    def test_ai_emotion_service(self):
        """测试AI情绪服务"""
        from app.services.ai_emotion_service import AIEmotionService

        mock_db = MagicMock()
        service = AIEmotionService(mock_db)
        assert service.db is mock_db

    def test_resource_optimizer(self):
        """测试资源优化器"""
        from app.services.ai_planning.resource_optimizer import AIResourceOptimizer

        mock_db = MagicMock()
        optimizer = AIResourceOptimizer(mock_db)
        assert optimizer.db is mock_db

    def test_schedule_optimizer(self):
        """测试进度优化器"""
        from app.services.ai_planning.schedule_optimizer import AIScheduleOptimizer

        mock_db = MagicMock()
        optimizer = AIScheduleOptimizer(mock_db)
        assert optimizer.db is mock_db

    def test_wbs_decomposer(self):
        """测试WBS分解器"""
        from app.services.ai_planning.wbs_decomposer import AIWbsDecomposer

        mock_db = MagicMock()
        decomposer = AIWbsDecomposer(mock_db)
        assert decomposer.db is mock_db

    def test_ai_structured_output(self):
        """测试AI结构化输出"""
        from app.services.ai_structured_output import extract_json_payload

        assert extract_json_payload('{"ok": true}') == {"ok": True}
        assert extract_json_payload("") is None


class TestAlertServicesBatch3:
    """告警服务测试"""

    def test_alert_efficiency(self):
        """测试告警效率服务"""
        from app.services.alert.alert_efficiency_service import calculate_basic_metrics
        from app.services.alert.rule_engine.condition_evaluator import ConditionEvaluator

        metrics = calculate_basic_metrics([], ConditionEvaluator())
        assert metrics["duplicate_rate"] == 0

    def test_alert_pdf(self):
        """测试告警PDF服务"""
        from app.services.alert.alert_pdf_service import calculate_alert_statistics

        stats = calculate_alert_statistics([])
        assert stats["total"] == 0
        assert stats["by_level"] == {}

    def test_alert_trend(self):
        """测试告警趋势服务"""
        from app.services.alert.alert_trend_service import generate_date_range
        from datetime import date

        keys = generate_date_range(date(2026, 3, 1), date(2026, 3, 3), "DAILY")
        assert keys == ["2026-03-01", "2026-03-02", "2026-03-03"]

    def test_exception_events(self):
        """测试异常事件服务"""
        from app.services.alert.exception_events_service import ExceptionEventsService

        mock_db = MagicMock()
        service = ExceptionEventsService(mock_db)
        assert service.db is mock_db

    def test_condition_evaluator(self):
        """测试条件评估器"""
        from app.services.alert.rule_engine.condition_evaluator import ConditionEvaluator

        evaluator = ConditionEvaluator()
        assert evaluator.level_priority("URGENT") > evaluator.level_priority("INFO")

    def test_wechat_alert(self):
        """测试微信告警服务"""
        from app.services.alert.wechat_alert_service import WeChatAlertService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        shortage = MagicMock()
        shortage.readiness_id = 9
        assert WeChatAlertService.send_shortage_alert(mock_db, shortage, "L2") is False
