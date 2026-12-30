# -*- coding: utf-8 -*-
"""opportunity_health_service单元测试"""
from app.services.sales.opportunity_health_service import HealthLevel

class TestHealthLevelInit:
    def test_init_with_db(self):
        member = HealthLevel('excellent')
        assert member is HealthLevel.EXCELLENT
        assert HealthLevel.__members__
