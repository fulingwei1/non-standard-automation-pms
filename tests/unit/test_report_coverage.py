# -*- coding: utf-8 -*-
"""report单元测试"""
from app.services.data_integrity.report import DataReportMixin

class TestDataReportMixinInit:
    def test_init(self):
        service = DataReportMixin()
        assert service is not None
