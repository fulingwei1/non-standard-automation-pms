# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 最佳实践服务"""
from decimal import Decimal
from unittest.mock import MagicMock

from app.schemas.best_practice import (
    ABCClassificationConfig,
    KittingTargetsRequest,
    ShortageEscalationConfig,
    StageKittingTarget,
    SupplierReclassifyConfig,
)
from app.services.best_practice_service import BestPracticeService


class TestBestPracticeServiceBusinessLogic:
    """最佳实践服务业务逻辑测试"""

    def test_abc_classification(self):
        mock_db = MagicMock()
        query = mock_db.query.return_value
        query.filter.return_value = query
        query.all.return_value = []
        query.group_by.return_value.all.return_value = []
        service = BestPracticeService(mock_db)
        result = service.abc_classification(ABCClassificationConfig())
        assert result is not None

    def test_set_kitting_targets(self):
        mock_db = MagicMock()
        project = MagicMock()
        project.id = 1
        project.project_code = "PJ261229001"
        project.project_name = "齐套项目"
        project.stage = "S3"
        query = mock_db.query.return_value
        query.filter.return_value = query
        query.first.return_value = project
        query.all.return_value = []
        service = BestPracticeService(mock_db)
        request = KittingTargetsRequest(
            targets=[StageKittingTarget(stage="S3", target_rate=Decimal("80"))]
        )
        result = service.set_kitting_targets(1, request)
        assert result is not None

    def test_shortage_escalation(self):
        mock_db = MagicMock()
        query = mock_db.query.return_value
        query.filter.return_value = query
        query.all.return_value = []
        service = BestPracticeService(mock_db)
        result = service.shortage_escalation(ShortageEscalationConfig())
        assert result is not None

    def test_supplier_reclassify(self):
        mock_db = MagicMock()
        query = mock_db.query.return_value
        query.filter.return_value = query
        query.all.return_value = []
        service = BestPracticeService(mock_db)
        result = service.supplier_reclassify(SupplierReclassifyConfig(), quarter_scores=[])
        assert result is not None
