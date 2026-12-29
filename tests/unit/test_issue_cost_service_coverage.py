# -*- coding: utf-8 -*-
"""issue_cost_service单元测试"""
from app.services.issue_cost_service import IssueCostService

class TestIssueCostServiceInit:
    def test_init_with_db(self):
        service = IssueCostService()
        assert service is not None
