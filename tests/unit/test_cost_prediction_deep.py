# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 成本预测服务"""
import pytest
from unittest.mock import MagicMock, patch


class TestCostPredictionServiceBusinessLogic:
    """成本预测服务业务逻辑测试"""

    def test_create_prediction(self):
        """测试创建预测"""
        try:
            from datetime import date
            from decimal import Decimal

            from app.models import EarnedValueData, Project
            from app.services.cost.cost_prediction_service import CostPredictionService

            mock_db = MagicMock()
            project = Project(
                id=1,
                project_code="DEEP-001",
                project_name="深度测试项目",
                planned_start_date=date(2024, 1, 1),
                planned_end_date=date(2024, 12, 31),
            )
            evm = EarnedValueData(
                id=1,
                project_id=project.id,
                project_code=project.project_code,
                period_type="MONTH",
                period_date=date(2024, 6, 30),
                budget_at_completion=Decimal("10000"),
                planned_value=Decimal("5000"),
                earned_value=Decimal("4500"),
                actual_cost=Decimal("4800"),
                cost_performance_index=Decimal("0.9375"),
                schedule_performance_index=Decimal("0.9"),
                actual_percent_complete=Decimal("45"),
                is_verified=True,
            )
            # 服务对 Project 走 filter().first()，对 EVM 走 filter().order_by() 与
            # filter().order_by().limit().all()，裸 MagicMock 会让 EVM 字段全是
            # MagicMock，比较运算直接 TypeError。
            mock_db.query.return_value.filter.return_value.first.return_value = project
            mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = evm
            mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
                evm
            ]

            service = CostPredictionService(mock_db)

            # 原调用 create_prediction(1, 6) 把 6 当成 prediction_version 传入，
            # 与当前签名 (project_id, prediction_version, use_ai, ...) 不符。
            result = service.create_prediction(
                project_id=1, prediction_version="V1.0", use_ai=False
            )

            assert result is not None
            assert result.project_id == 1
            assert result.prediction_method == "CPI_BASED"
        except ImportError:
            pytest.skip("Module not found")

    def test_get_latest_prediction(self):
        """测试获取最新预测"""
        try:
            from app.services.cost.cost_prediction_service import CostPredictionService

            mock_db = MagicMock()
            service = CostPredictionService(mock_db)

            result = service.get_latest_prediction(1)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_get_prediction_history(self):
        """测试获取预测历史"""
        try:
            from app.services.cost.cost_prediction_service import CostPredictionService

            mock_db = MagicMock()
            service = CostPredictionService(mock_db)

            result = service.get_prediction_history(1)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")