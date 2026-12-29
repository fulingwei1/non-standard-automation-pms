# -*- coding: utf-8 -*-
"""descriptions单元测试"""
from app.services.lead_priority_scoring.descriptions import DescriptionsMixin

class TestDescriptionsMixinInit:
    def test_init(self):
        service = DescriptionsMixin()
        assert service is not None
