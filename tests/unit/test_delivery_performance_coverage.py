# -*- coding: utf-8 -*-
"""delivery_performance单元测试"""
from app.services.procurement_analysis.delivery_performance import DeliveryPerformanceAnalyzer

class TestDeliveryPerformanceAnalyzerInit:
    def test_init_with_db(self):
        service = DeliveryPerformanceAnalyzer()
        assert service is not None
