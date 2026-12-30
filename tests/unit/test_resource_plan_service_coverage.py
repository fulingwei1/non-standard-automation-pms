# -*- coding: utf-8 -*-
"""resource_plan_service单元测试"""
from app.services.resource_plan_service import ResourcePlanService

class TestResourcePlanServiceInit:
    def test_init_with_db(self):
        service = ResourcePlanService()
        assert service is not None
