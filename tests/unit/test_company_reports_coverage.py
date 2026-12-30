# -*- coding: utf-8 -*-
"""company_reports单元测试"""
from app.services.template_report.company_reports import CompanyReportMixin

class TestCompanyReportMixinInit:
    def test_init_with_db(self):
        service = CompanyReportMixin()
        assert service is not None
