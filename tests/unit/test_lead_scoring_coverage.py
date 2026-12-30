# -*- coding: utf-8 -*-
"""lead_scoring单元测试"""
from app.services.lead_priority_scoring.lead_scoring import LeadScoringMixin

class TestLeadScoringMixinInit:
    def test_init(self):
        service = LeadScoringMixin()
        assert service is not None
