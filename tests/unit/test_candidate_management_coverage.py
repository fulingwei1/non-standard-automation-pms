# -*- coding: utf-8 -*-
"""candidate_management单元测试"""
from app.services.staff_matching.candidate_management import CandidateManager

class TestCandidateManagerInit:
    def test_init(self):
        service = CandidateManager()
        assert service is not None
