# -*- coding: utf-8 -*-
"""constants单元测试"""
from app.services.lead_priority_scoring.constants import ScoringConstants

class TestScoringConstantsInit:
    def test_init(self):
        service = ScoringConstants()
        assert service is not None
