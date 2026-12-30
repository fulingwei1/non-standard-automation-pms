# -*- coding: utf-8 -*-
"""inventory_management_facade单元测试"""
from unittest.mock import Mock

from app.services.inventory.inventory_management_facade import InventoryManagementService


class TestInventoryManagementServiceInit:
    def test_init(self):
        service = InventoryManagementService(Mock(), tenant_id=1)
        assert service is not None
        assert service.tenant_id == 1
