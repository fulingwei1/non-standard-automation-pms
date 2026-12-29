# -*- coding: utf-8 -*-
"""import_export_engine单元测试"""
from app.services.import_export_engine import ExcelExportEngine

class TestExcelExportEngineInit:
    def test_init_with_db(self):
        service = ExcelExportEngine()
        assert service is not None
