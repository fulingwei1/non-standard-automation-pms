# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 报表Excel服务"""
from app.services.report_excel_service import ReportExcelService


class TestReportExcelServiceBusinessLogic:
    """报表Excel服务业务逻辑测试"""

    def test_export_to_excel(self, tmp_path):
        data = {
            "year": 2026,
            "month": 12,
            "period": "2026-12",
            "summary": [{"user_name": "测试", "total_hours": 8}],
        }
        result = ReportExcelService.export_to_excel(data, "unit_report", str(tmp_path))
        assert result.endswith(".xlsx")
