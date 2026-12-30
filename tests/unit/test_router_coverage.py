# -*- coding: utf-8 -*-
"""router单元测试"""
from app.services.report_data_generation.router import ReportRouterMixin

class TestReportRouterMixinInit:
    def test_init(self):
        service = ReportRouterMixin()
        assert service is not None
