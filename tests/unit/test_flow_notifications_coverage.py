# -*- coding: utf-8 -*-
"""flow_notifications单元测试"""
from app.services.approval_engine.notify.flow_notifications import FlowNotificationsMixin

class TestFlowNotificationsMixinInit:
    def test_init(self):
        service = FlowNotificationsMixin()
        assert service is not None
