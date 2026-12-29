# -*- coding: utf-8 -*-
"""price_analysis单元测试"""
from app.services.procurement_analysis.price_analysis import PriceAnalyzer


class TestPriceAnalyzerInit:
    def test_static_api_available(self):
        assert hasattr(PriceAnalyzer, "get_price_fluctuation_data")
