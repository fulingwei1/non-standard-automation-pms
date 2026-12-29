# -*- coding: utf-8 -*-
"""comment_notifications单元测试"""
from app.services.approval_engine.notify.comment_notifications import CommentNotificationsMixin

class TestCommentNotificationsMixinInit:
    def test_init(self):
        service = CommentNotificationsMixin()
        assert service is not None
