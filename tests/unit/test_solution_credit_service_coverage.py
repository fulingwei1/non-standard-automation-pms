# -*- coding: utf-8 -*-
"""solution_credit_service单元测试"""
from app.services.solution_credit_service import CreditTransactionType

class TestCreditTransactionTypeInit:
    def test_init(self):
        service = CreditTransactionType()
        assert service is not None
