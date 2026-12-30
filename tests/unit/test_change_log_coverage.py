# -*- coding: utf-8 -*-
"""change_log单元测试"""
from app.services.stage_template.change_log import ChangeLogMixin

class TestChangeLogMixinInit:
    def test_init(self):
        service = ChangeLogMixin()
        assert service is not None
