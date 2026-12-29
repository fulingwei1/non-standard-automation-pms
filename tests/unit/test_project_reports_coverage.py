# -*- coding: utf-8 -*-
"""project_reports单元测试"""
from app.services.report_data_generation.project_reports import ProjectReportMixin

class TestProjectReportMixinInit:
    def test_init(self):
        service = ProjectReportMixin()
        assert service is not None
