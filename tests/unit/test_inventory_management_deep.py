# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 库存管理服务"""
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.services.inventory.inventory_management_facade import InventoryManagementService
from app.services.inventory.stock_update_service import InsufficientStockError


def _service(db=None):
    return InventoryManagementService(db or MagicMock(), tenant_id=1)


class TestInventoryManagementServiceBusinessLogic:
    """库存管理服务业务逻辑测试"""

    def test_get_stock(self):
        """查询指定物料库存"""
        db = MagicMock()
        stock = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = [stock]
        result = _service(db).get_stock(1)
        assert result == [stock]

    def test_reserve_material(self):
        """预留可用库存"""
        db = MagicMock()
        db.query.return_value.filter.return_value.scalar.return_value = Decimal("100")
        stock = MagicMock()
        stock.id = 1
        stock.available_quantity = Decimal("100")
        stock.reserved_quantity = Decimal("0")
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [stock]

        result = _service(db).reserve_material(1, Decimal("10"))

        assert result is not None
        db.add.assert_called()
        db.commit.assert_called()

    def test_reserve_material_insufficient_stock(self):
        """可用库存不足时拒绝预留"""
        db = MagicMock()
        db.query.return_value.filter.return_value.scalar.return_value = Decimal("5")
        with pytest.raises(InsufficientStockError):
            _service(db).reserve_material(1, Decimal("10"))

    def test_cancel_reservation(self):
        """取消有效预留并回补库存"""
        db = MagicMock()
        reservation = MagicMock()
        reservation.status = "ACTIVE"
        reservation.remaining_quantity = Decimal("10")
        reservation.material_id = 1
        stock = MagicMock()
        stock.reserved_quantity = Decimal("10")
        stock.available_quantity = Decimal("0")

        query = db.query.return_value
        query.filter.return_value.first.return_value = reservation
        query.filter.return_value.all.return_value = [stock]

        result = _service(db).cancel_reservation(1, cancel_reason="测试取消")

        assert result.status == "CANCELLED"
        db.commit.assert_called()

    def test_analyze_aging(self):
        """库龄分析返回汇总结构"""
        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []
        result = _service(db).analyze_aging()
        assert "aging_summary" in result
        assert result["details"] == []
