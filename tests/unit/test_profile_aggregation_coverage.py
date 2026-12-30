# -*- coding: utf-8 -*-
"""profile_aggregation单元测试"""
from app.services.staff_matching.profile_aggregation import ProfileAggregator

class TestProfileAggregatorInit:
    def test_init(self):
        service = ProfileAggregator()
        assert service is not None
