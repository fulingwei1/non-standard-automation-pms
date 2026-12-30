# -*- coding: utf-8 -*-
"""shortage单元测试"""
from app.services.report_framework.adapters.shortage import ShortageReportAdapter

class TestShortageReportAdapterInit:
    def test_init(self):
        assert ShortageReportAdapter.__abstractmethods__
