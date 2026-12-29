# -*- coding: utf-8 -*-
"""gate_validators单元测试"""
from app.services.sales.gate_validators import ValidationResult

class TestValidationResultInit:
    def test_init_with_db(self):
        service = ValidationResult(True)
        assert service is not None
