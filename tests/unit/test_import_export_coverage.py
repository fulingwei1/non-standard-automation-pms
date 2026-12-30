# -*- coding: utf-8 -*-
"""import_export单元测试"""
from app.services.stage_template.import_export import ImportExportMixin

class TestImportExportMixinInit:
    def test_init(self):
        service = ImportExportMixin()
        assert service is not None
