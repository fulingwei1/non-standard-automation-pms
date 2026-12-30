# -*- coding: utf-8 -*-
"""opportunity_scoring单元测试"""
from app.services.lead_priority_scoring.opportunity_scoring import OpportunityScoringMixin

class TestOpportunityScoringMixinInit:
    def test_init(self):
        service = OpportunityScoringMixin()
        assert service is not None
