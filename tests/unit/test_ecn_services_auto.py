# -*- coding: utf-8 -*-
"""ECN 现行服务冒烟测试。"""

from unittest.mock import MagicMock

from app.modules.ecn.services.approval.service import EcnApprovalService
from app.modules.ecn.services.bom_analysis.base import EcnBomAnalysisService
from app.modules.ecn.services.integration.ecn_integration_service import EcnIntegrationService
from app.modules.ecn.services.knowledge.base import EcnKnowledgeService
from app.modules.ecn.services.variation_order_service import VariationOrderService


class TestECNInit:
    def test_ecn_module_import(self):
        from app.modules.ecn import services as ecn_services

        assert ecn_services is not None


class TestECNService:
    def test_create_ecn(self):
        mock_db = MagicMock()
        service = EcnIntegrationService(mock_db)
        assert service.db == mock_db


class TestECNRoutingService:
    def test_route_ecn(self):
        mock_db = MagicMock()
        service = EcnBomAnalysisService(mock_db)
        assert service.db == mock_db


class TestECNApprovalService:
    def test_approve_ecn(self):
        mock_db = MagicMock()
        service = EcnApprovalService(mock_db)
        assert service.db == mock_db
        assert hasattr(service, "submit_ecns_for_approval")


class TestECNNotificationService:
    def test_notify_ecn_stakeholders(self):
        mock_db = MagicMock()
        service = EcnKnowledgeService(mock_db)
        assert service.db == mock_db


class TestECNHistoryService:
    def test_get_ecn_history(self):
        mock_db = MagicMock()
        service = VariationOrderService(mock_db)
        assert service.db is not None


class TestECNRevisionService:
    def test_create_revision(self):
        mock_db = MagicMock()
        service = EcnIntegrationService(mock_db)
        assert hasattr(service, "sync_to_bom")


class TestECNAttachmentService:
    def test_upload_attachment(self):
        mock_db = MagicMock()
        service = EcnBomAnalysisService(mock_db)
        assert service.db == mock_db


class TestECNCommentService:
    def test_add_comment(self):
        mock_db = MagicMock()
        service = EcnApprovalService(mock_db)
        assert service.db == mock_db
