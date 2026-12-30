# -*- coding: utf-8 -*-
"""scheduling_suggestion_service单元测试"""
from app.services.scheduling_suggestion_service import SchedulingSuggestionService

class TestSchedulingSuggestionServiceInit:
    def test_init(self):
        service = SchedulingSuggestionService()
        assert service is not None
