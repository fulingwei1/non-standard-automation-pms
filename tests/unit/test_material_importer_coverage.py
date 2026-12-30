# -*- coding: utf-8 -*-
"""material_importer单元测试"""
from app.services.unified_import.material_importer import MaterialImporter

class TestMaterialImporterInit:
    def test_init(self):
        service = MaterialImporter()
        assert service is not None
