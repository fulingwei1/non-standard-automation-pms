# -*- coding: utf-8 -*-
"""evm_service单元测试"""
from app.services.evm_service import EVMCalculator

class TestEVMCalculatorInit:
    def test_init_with_db(self):
        service = EVMCalculator()
        assert service is not None
