# -*- coding: utf-8 -*-
"""node_operations单元测试"""
from app.services.stage_instance.node_operations import NodeOperationsMixin

class TestNodeOperationsMixinInit:
    def test_init(self):
        service = NodeOperationsMixin()
        assert service is not None
