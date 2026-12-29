# -*- coding: utf-8 -*-
"""reminder_notifications单元测试"""
from app.services.approval_engine.notify.reminder_notifications import ReminderNotificationsMixin

class TestReminderNotificationsMixinInit:
    def test_init(self):
        service = ReminderNotificationsMixin()
        assert service is not None
