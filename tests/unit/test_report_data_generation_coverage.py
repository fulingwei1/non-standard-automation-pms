# -*- coding: utf-8 -*-
"""report_data_generation单元测试"""
from unittest.mock import Mock
from app.services.report_framework.adapters.report_data_generation import ReportDataGenerationAdapter

class TestReportDataGenerationAdapterInit:
    def test_init(self):
        service = ReportDataGenerationAdapter(Mock(), 'project_weekly')
        assert service is not None
        assert getattr(service, 'db', None) is not None or getattr(service, 'session', None) is not None
