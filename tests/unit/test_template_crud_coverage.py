# -*- coding: utf-8 -*-
"""template_crud单元测试"""
from app.services.stage_template.template_crud import TemplateCrudMixin

class TestTemplateCrudMixinInit:
    def test_init(self):
        service = TemplateCrudMixin()
        assert service is not None
