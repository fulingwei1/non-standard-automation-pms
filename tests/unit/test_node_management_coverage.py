# -*- coding: utf-8 -*-
"""node_management单元测试"""
from app.services.stage_template.node_management import NodeManagementMixin

class TestNodeManagementMixinInit:
    def test_init(self):
        service = NodeManagementMixin()
        assert service is not None
