# -*- coding: utf-8 -*-
"""progress_query单元测试"""
from app.services.stage_instance.progress_query import ProgressQueryMixin

class TestProgressQueryMixinInit:
    def test_init(self):
        service = ProgressQueryMixin()
        assert service is not None
