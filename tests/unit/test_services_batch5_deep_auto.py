# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 服务模块批量5"""
from unittest.mock import MagicMock


class TestAcceptanceServicesDeep:
    """验收服务深入测试"""

    def test_report_utils(self):
        """测试报表工具"""
        from app.services.acceptance.report_utils import get_report_version

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
        version = get_report_version(mock_db, order_id=1, report_type="FAT")
        assert version == 1

    def test_acceptance_approval_service(self):
        """测试验收审批服务"""
        from app.services.acceptance_approval.service import AcceptanceApprovalService

        mock_db = MagicMock()
        service = AcceptanceApprovalService(mock_db)
        assert service.db is mock_db
        assert service.engine is not None

    def test_acceptance_completion_service(self):
        """测试验收完成服务"""
        from app.services.acceptance_completion_service import validate_required_check_items

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        validate_required_check_items(mock_db, order_id=1)


class TestAlertServicesDeep:
    """告警服务深入测试"""

    def test_alert_efficiency_service(self):
        """测试告警效率服务"""
        from app.services.alert.alert_efficiency_service import calculate_basic_metrics
        from app.services.alert.rule_engine.condition_evaluator import ConditionEvaluator

        metrics = calculate_basic_metrics([], ConditionEvaluator())
        assert metrics["processing_rate"] == 0
        assert metrics["timely_processing_rate"] == 0

    def test_alert_response_service(self):
        """测试告警响应服务"""
        from app.services.alert.alert_response_service import (
            AlertResponseService,
            calculate_response_times,
        )

        mock_db = MagicMock()
        service = AlertResponseService(mock_db)
        assert service.db is mock_db
        assert calculate_response_times([]) == []

    def test_alert_subscription_service(self):
        """测试告警订阅服务"""
        from app.services.alert.alert_subscription_service import AlertSubscriptionService

        mock_db = MagicMock()
        service = AlertSubscriptionService(mock_db)
        assert service.db is mock_db

    def test_alert_trend_service(self):
        """测试告警趋势服务"""
        from app.services.alert.alert_trend_service import build_summary_statistics, get_period_key
        from datetime import datetime

        summary = build_summary_statistics([])
        assert summary["by_level"] == {}
        assert get_period_key(datetime(2026, 3, 15, 8, 0, 0), "DAILY") == "2026-03-15"

    def test_exception_events_service(self):
        """测试异常事件服务"""
        from app.services.alert.exception_events_service import ExceptionEventsService

        mock_db = MagicMock()
        service = ExceptionEventsService(mock_db)
        assert service.db is mock_db

    def test_milestone_alert_service(self):
        """测试里程碑告警服务"""
        from app.services.alert.milestone_alert_service import MilestoneAlertService

        mock_db = MagicMock()
        service = MilestoneAlertService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "check_milestone_alerts")

    def test_wechat_alert_service(self):
        """测试微信告警服务"""
        from app.services.alert.wechat_alert_service import WeChatAlertService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        shortage = MagicMock()
        shortage.readiness_id = 1
        sent = WeChatAlertService.send_shortage_alert(mock_db, shortage, "L1")
        assert sent is False


class TestApprovalAdaptersDeep:
    """审批适配器深入测试"""

    def test_acceptance_adapter(self):
        """测试验收适配器"""
        from app.services.approval_engine.adapters.acceptance import (
            AcceptanceOrderApprovalAdapter,
        )

        mock_db = MagicMock()
        adapter = AcceptanceOrderApprovalAdapter(mock_db)
        assert adapter.db is mock_db
        assert adapter.entity_type == "ACCEPTANCE_ORDER"

    def test_contract_adapter(self):
        """测试合同适配器"""
        from app.services.approval_engine.adapters.contract import ContractApprovalAdapter

        mock_db = MagicMock()
        adapter = ContractApprovalAdapter(mock_db)
        assert adapter.db is mock_db

    def test_ecn_adapter(self):
        """测试ECN适配器"""
        from app.services.approval_engine.adapters.ecn import EcnApprovalAdapter

        mock_db = MagicMock()
        adapter = EcnApprovalAdapter(mock_db)
        assert adapter.db is mock_db
        assert adapter.entity_type == "ECN"


class TestAIPlanningServicesDeep:
    """AI规划服务深入测试"""

    def test_glm_service(self):
        """测试GLM服务"""
        from app.services.ai_planning.glm_service import GLMService

        service = GLMService(api_key=None)
        assert service.is_available() is False
        assert service.chat([{"role": "user", "content": "hi"}]) is None

    def test_resource_optimizer(self):
        """测试资源优化器"""
        from app.services.ai_planning.resource_optimizer import AIResourceOptimizer

        mock_db = MagicMock()
        optimizer = AIResourceOptimizer(mock_db)
        assert optimizer.db is mock_db

    def test_wbs_decomposer(self):
        """测试WBS分解器"""
        from app.services.ai_planning.wbs_decomposer import AIWbsDecomposer

        mock_db = MagicMock()
        decomposer = AIWbsDecomposer(mock_db)
        assert decomposer.db is mock_db


class TestAIServicesDeep:
    """AI服务深入测试"""

    def test_ai_assessment_service(self):
        """测试AI评估服务"""
        from app.services.ai_assessment_service import AIAssessmentService

        service = AIAssessmentService()
        assert isinstance(service.is_available(), bool)
        assert service.enabled == bool(service.api_key)

    def test_ai_emotion_service(self):
        """测试AI情绪服务"""
        from app.services.ai_emotion_service import AIEmotionService

        mock_db = MagicMock()
        service = AIEmotionService(mock_db)
        assert service.db is mock_db
        assert service.model


class TestAdvantageProductServiceDeep:
    """优势产品服务深入测试"""

    def test_advantage_product_import_service(self):
        """测试优势产品导入服务"""
        from app.services.advantage_product_import_service import parse_product_from_cell

        product_code, product_name = parse_product_from_cell("KC2700", None, 1, 1)
        assert product_code is None
        assert product_name == "KC2700"
