# -*- coding: utf-8 -*-
"""contract_service单元测试"""
from app.services.sales.contract_service import ContractService

class TestContractServiceInit:
    def test_init_with_db(self):
        service = ContractService()
        assert service is not None
