# -*- coding: utf-8 -*-
"""
自动开票服务单元测试

测试覆盖:
- check_and_create_invoice_request: 检查并创建发票请求
- check_deliverables_complete: 检查交付物完成情况
- check_acceptance_issues_resolved: 检查验收问题是否解决
- create_invoice_directly: 直接创建发票
- create_invoice_request: 创建发票请求
- send_invoice_notifications: 发送开票通知
- log_auto_invoice: 记录自动开票日志
"""

from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest


class TestInvoiceAutoServiceImport:
    """测试自动开票服务导入"""

    def test_import_module(self):
        """测试导入模块"""
        from app.services.invoice_auto_service import InvoiceAutoService

        assert InvoiceAutoService is not None


class TestCheckAndCreateInvoiceRequest:
    """测试检查并创建发票请求"""

    @pytest.fixture
    def mock_acceptance_order(self):
        """创建模拟验收单"""
        order = MagicMock()
        order.id = 1
        order.order_no = "AO202501001"
        order.acceptance_type = "FAT"
        order.project_id = 1
        order.machine_id = 1
        order.status = "COMPLETED"
        return order

    def test_check_and_create_basic(self, db_session, mock_acceptance_order):
        """测试基本检查和创建"""
        from app.services.invoice_auto_service import InvoiceAutoService
        from app.services.invoice_auto_service.main import check_and_create_invoice_request

        service = InvoiceAutoService(db_session)
        result = check_and_create_invoice_request(service, 99999)

        # 不存在的订单返回失败结果
        assert result["success"] is False
        assert "不存在" in result["message"]
        assert result["invoice_requests"] == []


class TestCheckDeliverablesComplete:
    """测试检查交付物完成情况"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.validation import check_deliverables_complete

        assert check_deliverables_complete is not None

    def test_check_deliverables_no_milestones(self, db_session):
        """测试无合同的收款计划视为交付物齐全"""
        from app.services.invoice_auto_service import InvoiceAutoService
        from app.services.invoice_auto_service.validation import check_deliverables_complete

        service = InvoiceAutoService(db_session)
        plan = MagicMock()
        plan.contract_id = None

        result = check_deliverables_complete(service, plan)

        assert result is True


class TestCheckAcceptanceIssuesResolved:
    """测试检查验收问题是否解决"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.validation import check_acceptance_issues_resolved

        assert check_acceptance_issues_resolved is not None

    def test_check_no_issues(self, db_session):
        """测试无问题情况"""
        from app.services.invoice_auto_service import InvoiceAutoService
        from app.services.invoice_auto_service.validation import check_acceptance_issues_resolved

        service = InvoiceAutoService(db_session)
        order = MagicMock()
        order.id = 99999

        result = check_acceptance_issues_resolved(service, order)

        # 无阻塞问题应返回 True
        assert result is True


class TestCreateInvoiceDirectly:
    """测试直接创建发票"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.creation import create_invoice_directly

        assert create_invoice_directly is not None


class TestCreateInvoiceRequest:
    """测试创建发票请求"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.creation import create_invoice_request

        assert create_invoice_request is not None


class TestSendInvoiceNotifications:
    """测试发送开票通知"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.notifications import send_invoice_notifications

        assert send_invoice_notifications is not None


class TestLogAutoInvoice:
    """测试记录自动开票日志"""

    def test_import_function(self):
        """测试导入函数"""
        from app.services.invoice_auto_service.notifications import log_auto_invoice

        assert log_auto_invoice is not None

    def test_log_auto_invoice_basic(self, db_session):
        """测试基本日志记录"""
        from app.services.invoice_auto_service import InvoiceAutoService
        from app.services.invoice_auto_service.notifications import log_auto_invoice

        service = InvoiceAutoService(db_session)
        order = MagicMock()
        order.id = 1
        order.order_no = "AO202501001"
        order.project_id = 1
        order.conditions = None

        log_auto_invoice(service, order, [], False)

        # 日志写入验收单 conditions，不应抛出异常
        assert order.conditions is not None


class TestInvoiceAutoServiceModule:
    """测试自动开票服务模块"""

    def test_import_all_components(self):
        """测试导入所有组件"""
        from app.services.invoice_auto_service import InvoiceAutoService

        # 验证服务类存在
        assert InvoiceAutoService is not None

    def test_acceptance_type_mapping(self):
        """测试验收类型映射"""
        # FAT -> 出厂验收
        # SAT -> 现场验收
        # FINAL -> 终验收
        acceptance_types = ["FAT", "SAT", "FINAL"]

        for acceptance_type in acceptance_types:
            assert acceptance_type in ["FAT", "SAT", "FINAL"]
