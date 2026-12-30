# -*- coding: utf-8 -*-
"""initialization单元测试"""
from app.services.stage_instance.initialization import InitializationMixin

class TestInitializationMixinInit:
    def test_init(self):
        service = InitializationMixin()
        assert service is not None
