# -*- coding: utf-8 -*-
"""project_filter单元测试"""
from app.services.data_scope.project_filter import ProjectFilterService

class TestProjectFilterServiceInit:
    def test_init(self):
        service = ProjectFilterService()
        assert service is not None
