# -*- coding: utf-8 -*-
"""pricing_engine单元测试"""
from app.services.sales.cost.pricing_engine import PricingEngine

class TestPricingEngineInit:
    def test_init_with_db(self):
        service = PricingEngine()
        assert service is not None
