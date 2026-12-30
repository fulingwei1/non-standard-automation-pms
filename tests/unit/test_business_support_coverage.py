# -*- coding: utf-8 -*-
"""business_support单元测试"""
from app.services.report_framework.adapters.business_support import BusinessSupportReportAdapter

class TestBusinessSupportReportAdapterInit:
    def test_init(self):
        assert BusinessSupportReportAdapter.__abstractmethods__
