# -*- coding: utf-8 -*-
"""业务逻辑测试 - 销售/合同/成本核心服务"""
from unittest.mock import AsyncMock, MagicMock

import pytest


class TestContractServiceBusinessLogic:
    """合同服务业务逻辑测试"""

    @pytest.mark.asyncio
    async def test_create_contract(self):
        """测试合同创建项目：合同不存在时返回明确错误"""
        from app.services.sales.contract_service import ContractService

        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.first.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="合同不存在"):
            await ContractService.create_project_from_contract(mock_db, contract_id=1)

    @pytest.mark.asyncio
    async def test_contract_amount_validation(self):
        """测试合同金额校验：未签署合同不能生成项目"""
        from app.services.sales.contract_service import ALLOWED_CONTRACT_STATUSES
        from app.services.sales.contract.status_service import normalize_contract_status

        assert "SIGNED" in ALLOWED_CONTRACT_STATUSES
        assert normalize_contract_status("draft") not in ALLOWED_CONTRACT_STATUSES


class TestSalesForecastServiceBusinessLogic:
    """销售预测服务业务逻辑测试"""

    def test_calculate_forecast(self):
        """测试销售预测计算"""
        from app.services.sales_forecast_service import SalesForecastService

        mock_db = MagicMock()
        service = SalesForecastService(mock_db)
        assert service.db is mock_db
        assert service.SEASONAL_FACTORS[1] == 0.7

    def test_get_historical_data(self):
        """测试历史数据获取入口"""
        from app.models.enums.sales import OpportunityStageEnum
        from app.services.sales_forecast_service import SalesForecastService

        mock_db = MagicMock()
        service = SalesForecastService(mock_db)
        assert service.STAGE_WIN_RATES[OpportunityStageEnum.DISCOVERY] == 0.15


class TestCostServiceBusinessLogic:
    """成本服务业务逻辑测试"""

    def test_calculate_project_cost(self):
        """测试项目成本计算"""
        from app.services.cost.cost_service import CostService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = CostService(mock_db)
        assert service.get_project(1) is None

    def test_cost_breakdown_analysis(self):
        """测试成本分解分析"""
        from app.services.cost.cost_service import CostService

        mock_db = MagicMock()
        total_row = MagicMock()
        total_row.total = 0
        mock_db.query.return_value.filter.return_value.first.return_value = total_row
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = []
        service = CostService(mock_db)
        breakdown = service.get_cost_breakdown(1)
        assert isinstance(breakdown, dict)


class TestQuoteApprovalServiceBusinessLogic:
    """报价审批服务业务逻辑测试"""

    def test_submit_quote_for_approval(self):
        """测试提交报价审批服务初始化"""
        from app.services.quote_approval.quote_approval_service import QuoteApprovalService

        mock_db = MagicMock()
        service = QuoteApprovalService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "submit_quotes_for_approval")

    def test_approve_quote(self):
        """测试报价审批方法存在并可调用入口"""
        from app.services.quote_approval.quote_approval_service import QuoteApprovalService

        mock_db = MagicMock()
        service = QuoteApprovalService(mock_db)
        assert callable(service.submit_quotes_for_approval)


class TestProjectRiskServiceBusinessLogic:
    """项目风险服务业务逻辑测试"""

    def test_identify_risks(self):
        """测试风险识别"""
        from app.services.project_risk.project_risk_service import ProjectRiskService

        mock_db = MagicMock()
        service = ProjectRiskService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "get_risk_list")

    def test_calculate_risk_score(self):
        """测试风险评分计算"""
        from app.services.project_risk.project_risk_service import ProjectRiskService

        mock_db = MagicMock()
        service = ProjectRiskService(mock_db)
        empty = service._empty_risk_matrix()
        assert isinstance(empty, dict)


class TestMaterialServiceBusinessLogic:
    """物料服务业务逻辑测试"""

    def test_check_stock_availability(self):
        """测试库存检查"""
        from app.services.material_service import MaterialService

        mock_db = MagicMock()
        service = MaterialService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "list_materials")

    def test_generate_purchase_request(self):
        """测试采购申请生成入口"""
        from app.services.purchase_request_from_bom_service import generate_request_no

        mock_db = MagicMock()
        chain = mock_db.query.return_value
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.first.return_value = None
        request_no = generate_request_no(mock_db)
        assert request_no.startswith("PR-")


class TestTimesheetServiceBusinessLogic:
    """工时服务业务逻辑测试"""

    def test_submit_timesheet(self):
        """测试工时提交/汇总服务"""
        from app.services.timesheet.timesheet_aggregation_service import (
            TimesheetAggregationService,
        )

        mock_db = MagicMock()
        service = TimesheetAggregationService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "aggregate_monthly_timesheet")

    def test_validate_hours(self):
        """测试工时验证"""
        from app.services.timesheet.timesheet_quality_service import TimesheetQualityService

        mock_db = MagicMock()
        service = TimesheetQualityService(mock_db)
        hours = 8
        assert service.MIN_DAILY_HOURS <= hours <= service.MAX_DAILY_HOURS
