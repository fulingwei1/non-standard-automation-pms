# -*- coding: utf-8 -*-
"""contract_enhanced单元测试"""
from app.services.sales.contract_enhanced import ContractEnhancedService

class TestContractEnhancedServiceInit:
    def test_init_with_db(self):
        service = ContractEnhancedService()
        assert service is not None
