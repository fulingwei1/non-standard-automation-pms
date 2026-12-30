# -*- coding: utf-8 -*-
"""pdf_export_service单元测试"""
from app.services.pdf_export_service import PDFExportService

class TestPDFExportServiceInit:
    def test_init_with_db(self):
        service = PDFExportService()
        assert service is not None
