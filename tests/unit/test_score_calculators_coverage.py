# -*- coding: utf-8 -*-
"""score_calculators单元测试"""
from app.services.staff_matching.score_calculators import SkillScoreCalculator

class TestSkillScoreCalculatorInit:
    def test_init(self):
        service = SkillScoreCalculator()
        assert service is not None
