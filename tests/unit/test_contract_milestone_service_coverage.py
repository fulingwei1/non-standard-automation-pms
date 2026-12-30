# -*- coding: utf-8 -*-
"""contract_milestone_service单元测试"""
from app.services.sales.contract_milestone_service import MilestoneType

class TestMilestoneTypeInit:
    def test_init_with_db(self):
        member = MilestoneType('payment')
        assert member is MilestoneType.PAYMENT
        assert MilestoneType.__members__
