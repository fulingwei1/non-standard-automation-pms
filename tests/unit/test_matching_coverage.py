# -*- coding: utf-8 -*-
"""matching单元测试"""
from app.services.staff_matching.matching import MatchingEngine

class TestMatchingEngineInit:
    def test_init(self):
        service = MatchingEngine()
        assert service is not None
