# -*- coding: utf-8 -*-
"""export单元测试"""
from app.services.data_integrity.export import ExportMixin

class TestExportMixinInit:
    def test_init(self):
        service = ExportMixin()
        assert service is not None
