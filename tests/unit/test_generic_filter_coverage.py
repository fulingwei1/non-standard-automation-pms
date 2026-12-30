# -*- coding: utf-8 -*-
"""generic_filter单元测试"""
from app.services.data_scope.generic_filter import GenericFilterService

class TestGenericFilterServiceInit:
    def test_init(self):
        service = GenericFilterService()
        assert service is not None
