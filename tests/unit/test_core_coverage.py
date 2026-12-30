# -*- coding: utf-8 -*-
"""core单元测试"""
from app.services.report_data_generation.core import ReportDataGenerationCore

class TestReportDataGenerationCoreInit:
    def test_init(self):
        service = ReportDataGenerationCore()
        assert service is not None
