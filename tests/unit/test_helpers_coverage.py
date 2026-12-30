# -*- coding: utf-8 -*-
"""helpers单元测试"""
from app.services.stage_template.helpers import HelpersMixin

class TestHelpersMixinInit:
    def test_init(self):
        service = HelpersMixin()
        assert service is not None
