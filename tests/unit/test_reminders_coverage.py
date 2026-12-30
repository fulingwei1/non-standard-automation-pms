# -*- coding: utf-8 -*-
"""reminders单元测试"""
from app.services.data_integrity.reminders import RemindersMixin

class TestRemindersMixinInit:
    def test_init(self):
        service = RemindersMixin()
        assert service is not None
