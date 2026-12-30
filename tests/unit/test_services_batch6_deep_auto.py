# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 服务模块批量6"""
from unittest.mock import MagicMock

import pytest


class TestProjectServicesBatch6:
    """项目服务批量测试"""

    def test_project_budget_service(self):
        """测试项目预算服务"""
        from app.services.budget_analysis_service import BudgetAnalysisService

        mock_db = MagicMock()
        service = BudgetAnalysisService(mock_db)
        assert service.db is mock_db
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="项目不存在"):
            service.get_budget_execution_analysis(1)

    def test_project_change_service(self):
        """测试项目变更服务"""
        from app.services.project_change_requests.service import ProjectChangeRequestsService

        mock_db = MagicMock()
        service = ProjectChangeRequestsService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "list_change_requests")

    def test_project_closure_service(self):
        """测试项目关闭服务"""
        from app.services.project.closure_readiness_service import ClosureReadinessService

        mock_db = MagicMock()
        service = ClosureReadinessService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "check_readiness")

    def test_project_completion_service(self):
        """测试项目完成服务"""
        from app.services.project.closure_readiness_service import ClosureReadinessService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        service = ClosureReadinessService(mock_db)
        result = service.check_readiness(project_id=999999)
        assert result["ready"] is False
        assert "项目不存在" in result["missing_items"]


class TestProductionServicesBatch6:
    """生产服务批量测试"""

    def test_production_capacity_service(self):
        """测试产能服务"""
        from app.services.production.capacity.capacity_service import CapacityAnalysisService

        mock_db = MagicMock()
        service = CapacityAnalysisService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "identify_bottlenecks")

    def test_production_schedule_service(self):
        """测试生产排期服务"""
        from app.services.production_schedule_service import ProductionScheduleService

        mock_db = MagicMock()
        service = ProductionScheduleService(mock_db)
        assert service.db is mock_db
        assert "PENDING" in service.GANTT_COLOR_MAP

    def test_production_quality_service(self):
        """测试生产质量服务"""
        from app.services.production.quality_service import ProductionQualityService

        mock_db = MagicMock()
        service = ProductionQualityService(mock_db)
        assert service.db is mock_db
        assert hasattr(service, "list_inspections")


class TestPurchaseServicesBatch6:
    """采购服务批量测试"""

    def test_purchase_order_service(self):
        """测试采购订单服务"""
        from app.services.purchase.purchase_service import PurchaseService

        mock_db = MagicMock()
        query = MagicMock()
        query.options.return_value = query
        query.filter.return_value = query
        query.order_by.return_value = query
        query.offset.return_value = query
        query.limit.return_value = query
        query.all.return_value = []
        mock_db.query.return_value = query
        service = PurchaseService(mock_db)
        assert service.get_purchase_orders() == []
        assert PurchaseService._decimal_or_zero(None) == 0

    def test_purchase_request_service(self):
        """测试采购申请服务"""
        from app.services.purchase_request_from_bom_service import generate_request_no

        mock_db = MagicMock()
        chain = mock_db.query.return_value
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.first.return_value = None
        request_no = generate_request_no(mock_db)
        assert request_no.startswith("PR-")


class TestQualityServicesBatch6:
    """质量服务批量测试"""

    def test_quality_inspection_service(self):
        """测试质检服务"""
        from app.services.quality_service import QualityService

        assert hasattr(QualityService, "create_inspection")
        assert QualityService.create_inspection is not None

    def test_quality_issue_service(self):
        """测试质量问题服务"""
        from app.services.production.quality_service import ProductionQualityService

        mock_db = MagicMock()
        service = ProductionQualityService(mock_db)
        query = mock_db.query.return_value
        query.count.return_value = 0
        query.offset.return_value.limit.return_value.all.return_value = []
        result = service.list_inspections(skip=0, limit=10)
        assert result["total"] == 0
        assert result["items"] == []


class TestInventoryServicesBatch6:
    """库存服务批量测试"""

    def test_inventory_service(self):
        """测试库存服务"""
        from app.services.inventory.inventory_management_facade import InventoryManagementService

        mock_db = MagicMock()
        service = InventoryManagementService(mock_db, tenant_id=1)
        assert service.db is mock_db
        assert service.tenant_id == 1

    def test_stock_service(self):
        """测试库存查询服务"""
        from app.services.inventory.stock_query_service import StockQueryService

        mock_db = MagicMock()
        service = StockQueryService(mock_db, tenant_id=1)
        assert service.db is mock_db


class TestHRServicesBatch6:
    """人事服务批量测试"""

    def test_employee_service(self):
        """测试员工服务"""
        from app.services.employee_performance.employee_performance_service import (
            EmployeePerformanceService,
        )

        mock_db = MagicMock()
        service = EmployeePerformanceService(mock_db)
        assert service.db is mock_db
        user = MagicMock()
        user.id = 8
        user.is_superuser = True
        user.tenant_id = None
        assert service.check_performance_view_permission(user, target_user_id=8) is True

    def test_attendance_service(self):
        """测试考勤/工时质量服务"""
        from app.services.timesheet.timesheet_quality_service import TimesheetQualityService

        mock_db = MagicMock()
        service = TimesheetQualityService(mock_db)
        assert service.db is mock_db
        assert service.MAX_DAILY_HOURS == 16


class TestFinanceServicesBatch6:
    """财务服务批量测试"""

    @pytest.mark.asyncio
    async def test_invoice_service(self):
        """测试发票服务"""
        from app.services.invoice_service import InvoiceService

        code = await InvoiceService.generate_code()
        assert isinstance(code, str)
        assert code.startswith("INV")

    def test_payment_service(self):
        """测试付款服务"""
        from app.services.sales.payment_plan_service import PaymentPlanService

        mock_db = MagicMock()
        service = PaymentPlanService(mock_db)
        assert service.db is mock_db
        contract = MagicMock()
        contract.project_id = None
        assert service._validate_contract(contract) is False
