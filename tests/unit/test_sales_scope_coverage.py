# -*- coding: utf-8 -*-
"""sales_scope单元测试"""
from app.services.sales.sales_scope import SalesScopeContext

class TestSalesScopeContextInit:
    def test_init_with_db(self):
        service = SalesScopeContext('all', 1)
        assert service is not None
