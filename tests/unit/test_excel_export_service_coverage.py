# -*- coding: utf-8 -*-
"""excel_export_service单元测试"""
from app.services.excel_export_service import ExcelExportService

class TestExcelExportServiceInit:
    def test_init_with_db(self):
        service = ExcelExportService()
        assert service is not None
