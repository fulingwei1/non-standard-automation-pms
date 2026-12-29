# -*- coding: utf-8 -*-
"""revenue_service单元测试"""
from app.services.revenue_service import RevenueService

class TestRevenueServiceInit:
    def test_init(self):
        service = RevenueService()
        assert service is not None
