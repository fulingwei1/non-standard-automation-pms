# -*- coding: utf-8 -*-
"""follow_up_reminder_service单元测试"""
from app.services.sales.follow_up_reminder_service import ReminderType

class TestReminderTypeInit:
    def test_init_with_db(self):
        member = ReminderType('overdue_action')
        assert member is ReminderType.OVERDUE_ACTION
        assert ReminderType.__members__
