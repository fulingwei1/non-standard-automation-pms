# -*- coding: utf-8 -*-
"""request_efficiency单元测试"""
from app.services.procurement_analysis.request_efficiency import RequestEfficiencyAnalyzer

class TestRequestEfficiencyAnalyzerInit:
    def test_init_with_db(self):
        service = RequestEfficiencyAnalyzer()
        assert service is not None
