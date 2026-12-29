# -*- coding: utf-8 -*-
"""profit_analysis_service单元测试"""
from unittest.mock import Mock

from app.services.profit_analysis_service import ProfitAnalysisService
from tests.unit.test_profit_analysis_service import (
    _bind_profit_db,
    _make_contract,
    _make_profit_project,
)


class TestProfitAnalysisServiceInit:
    def test_init_with_db(self):
        mock_db = Mock()
        service = ProfitAnalysisService(mock_db)
        assert hasattr(service, "db")


def _service_with_profit_db(contract="100000", budget="80000", cogs_amount=0):
    mock_db = Mock()
    project = _make_profit_project(
        contract_amount=contract, budget_amount=budget
    )
    net_contract = _make_contract(contract)
    _bind_profit_db(
        mock_db, project, cogs_amount=cogs_amount, contract=net_contract
    )
    return ProfitAnalysisService(mock_db), mock_db, project


def _service_with_project(project):
    mock_db = Mock()
    mock_db.query.return_value.filter.return_value.first.return_value = project
    return ProfitAnalysisService(mock_db), mock_db


class TestProfitAnalysisServiceExtraCoverage:
    def test_calculate_project_profit_with_forecast(self):
        service, _, _ = _service_with_profit_db(cogs_amount=50000)

        result = service.calculate_project_profit(1)

        # 毛利 = 合同未税收入 100000 - 终验前 COGS 50000
        assert result["actual_profit"] == 50000
        assert result["revenue_ex_tax"] == 100000.0
        assert result["cogs_amount"] == 50000.0
        # 预测成本按预算补齐：80000，预测利润 20000
        assert result["forecast_profit"] == 20000
        assert result["has_forecast"] is True

    def test_calculate_project_profit_no_project(self):
        service, _ = _service_with_project(None)

        assert service.calculate_project_profit(99) == {"error": "项目不存在"}

    def test_calculate_gross_margin_actual_and_forecast(self):
        service, _, _ = _service_with_profit_db(cogs_amount=50000)

        actual = service.calculate_gross_margin(1)
        forecast = service.calculate_gross_margin(1, use_forecast=True)

        assert actual["gross_margin_rate"] == 50.0
        assert actual["is_forecast"] is False
        assert forecast["gross_margin_rate"] == 20.0
        assert forecast["is_forecast"] is True

    def test_calculate_gross_margin_invalid_contract(self):
        service, _, _ = _service_with_profit_db(contract="0", cogs_amount=0)

        assert service.calculate_gross_margin(1) == {"error": "合同金额无效"}

    def test_allocate_costs_default_distribution(self):
        service, _ = _service_with_project(_make_profit_project())
        service._get_actual_cost = Mock(return_value=100000)
        service._get_cost_by_type = Mock(return_value={"材料": 60000, "人工": 40000})

        result = service.allocate_costs(1, {})

        assert result["total_cost"] == 100000
        assert result["unallocated"] == 0
        assert len(result["allocated_costs"]) == 2

    def test_allocate_costs_ratio_and_fixed_amount(self):
        service, _ = _service_with_project(_make_profit_project())
        service._get_actual_cost = Mock(return_value=100000)

        result = service.allocate_costs(1, {"材料": 0.6, "人工": 30000})

        assert result["allocated_costs"] == [
            {"category": "材料", "amount": 60000.0},
            {"category": "人工", "amount": 30000},
        ]
        assert result["unallocated"] == 10000.0

    def test_allocate_costs_no_project(self):
        service, _ = _service_with_project(None)

        assert service.allocate_costs(99, {"材料": 0.5}) == {"error": "项目不存在"}
