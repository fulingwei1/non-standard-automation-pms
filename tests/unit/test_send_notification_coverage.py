# -*- coding: utf-8 -*-
"""send_notification单元测试"""
from app.services.approval_engine.notify.send_notification import SendNotificationMixin

class TestSendNotificationMixinInit:
    def test_init(self):
        service = SendNotificationMixin()
        assert service is not None
