# -*- coding: utf-8 -*-
"""generic_report单元测试"""
from app.services.template_report.generic_report import GenericReportMixin

class TestGenericReportMixinInit:
    def test_init_with_db(self):
        service = GenericReportMixin()
        assert service is not None
