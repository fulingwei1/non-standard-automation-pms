# -*- coding: utf-8 -*-
"""bom_importer单元测试"""
from app.services.unified_import.bom_importer import BomImporter

class TestBomImporterInit:
    def test_init(self):
        service = BomImporter()
        assert service is not None
