# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 销售目标服务"""
import pytest
from unittest.mock import MagicMock, patch

# SalesTargetService 属于已退役的销售目标 V2 链：它整体构建在
# app/models/sales/target_v2.py 的 SalesTargetV2 / TargetBreakdownLog 上，而这两张表已在
# 2026-07-05 合并进 sales_targets 并从主库删除、ORM 停止注册（见
# docs/database/table-survival-ledger-20260705.md 与 tests/test_sales_target.py 的同批处理），
# 且 app/ 内没有任何 API 入口引用该服务。
# 本文件四个用例的调用方式也与当前实现不符：
#   - 全部方法都是 @staticmethod，db 是第一个参数，不是构造函数参数；
#   - create_target / breakdown_target 的第二个参数是 pydantic 请求体，不是金额与年份；
#   - calculate_target_performance 在该类上根本不存在（活的是 SalesTeamService 的同名方法）。
# 按第三批 / 第十批先例标记 xfail 而非删除：服务若恢复，去掉标记即可。
pytestmark = pytest.mark.xfail(
    strict=False,
    reason="SalesTargetService 属已退役的销售目标 V2 链（表已删、ORM 未注册、无 API 入口），且用例签名与实现不符",
)


class TestSalesTargetServiceBusinessLogic:
    """销售目标服务业务逻辑测试"""

    def test_breakdown_target(self):
        """测试分解目标"""
        try:
            from app.services.sales_target_service import SalesTargetService

            mock_db = MagicMock()
            service = SalesTargetService(mock_db)

            result = service.breakdown_target(1, 100000, 2025)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_get_breakdown_tree(self):
        """测试获取分解树"""
        try:
            from app.services.sales_target_service import SalesTargetService

            mock_db = MagicMock()
            service = SalesTargetService(mock_db)

            result = service.get_breakdown_tree(1)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_create_target(self):
        """测试创建目标"""
        try:
            from app.services.sales_target_service import SalesTargetService

            mock_db = MagicMock()
            service = SalesTargetService(mock_db)

            result = service.create_target(1, 100000, 2025)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_calculate_target_performance(self):
        """测试计算目标绩效"""
        try:
            from app.services.sales_target_service import SalesTargetService

            mock_db = MagicMock()
            service = SalesTargetService(mock_db)

            result = service.calculate_target_performance(1)

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")