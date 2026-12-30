# -*- coding: utf-8 -*-
"""optimization_engine单元测试"""
from app.services.sales.cost.optimization_engine import OptimizationEngine

class TestOptimizationEngineInit:
    def test_init_with_db(self):
        service = OptimizationEngine()
        assert service is not None
