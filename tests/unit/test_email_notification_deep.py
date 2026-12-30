# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 邮件通知处理器"""
from unittest.mock import MagicMock

from app.services.notification.channels.email_handler import EmailChannelHandler
from app.services.notification.handlers.email_handler import EmailNotificationHandler


class TestEmailNotificationHandlerBusinessLogic:
    """邮件通知处理器业务逻辑测试"""

    def test_send(self):
        """邮件通道默认关闭时拒绝发送"""
        handler = EmailNotificationHandler(MagicMock())
        notification = MagicMock(notify_target="test@example.com", notify_email=None, notify_user_id=None)
        alert = MagicMock()

        try:
            handler.send(notification, alert)
        except ValueError as exc:
            assert "disabled" in str(exc).lower() or "未启用" in str(exc) or "Email" in str(exc)
        else:
            raise AssertionError("EMAIL_ENABLED 默认关闭时应拒绝发送")

    def test_is_enabled(self):
        """默认配置下邮件渠道未启用"""
        handler = EmailChannelHandler(MagicMock(), "EMAIL")
        assert handler.is_enabled() is False

    def test_should_send(self):
        """无用户偏好时允许发送"""
        handler = EmailChannelHandler(MagicMock(), "EMAIL")
        assert handler.should_send(None, "NORMAL") is True
