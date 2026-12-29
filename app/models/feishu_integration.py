# -*- coding: utf-8 -*-
"""飞书消息通知集成：租户配置与发送日志。"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Index,
)

from app.models.base import Base, TimestampMixin


class FeishuTenantSettings(Base, TimestampMixin):
    """飞书通知租户级配置（默认全关，不干扰存量租户）。"""

    __tablename__ = "feishu_tenant_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_feishu_tenant_settings"),
        {"comment": "飞书消息通知租户配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )

    # 总开关
    enabled = Column(Boolean, nullable=False, default=False, comment="飞书通知总开关")

    # 分场景开关
    approval_todo_enabled = Column(
        Boolean, nullable=False, default=False, comment="审批待办通知"
    )
    project_overdue_enabled = Column(
        Boolean, nullable=False, default=False, comment="项目超期预警"
    )
    acceptance_payment_enabled = Column(
        Boolean, nullable=False, default=False, comment="终验/尾款催办"
    )
    ipo_control_enabled = Column(
        Boolean, nullable=False, default=False, comment="IPO内控拦截提醒"
    )

    # 连接方式：webhook | app
    connection_mode = Column(
        String(20), nullable=False, default="webhook", comment="连接方式 webhook/app"
    )

    # 自定义机器人 Webhook
    webhook_url = Column(String(500), comment="自定义机器人 Webhook URL")
    webhook_secret = Column(String(200), comment="Webhook 加签 Secret（明文仅存库）")

    # 自建应用凭证
    app_id = Column(String(100), comment="飞书自建应用 App ID")
    app_secret = Column(String(200), comment="飞书自建应用 App Secret")
    default_receive_id = Column(
        String(100), comment="自建应用默认接收人/群 chat_id 或 open_id"
    )
    default_receive_id_type = Column(
        String(30), default="chat_id", comment="接收人类型 chat_id/open_id/user_id"
    )

    # 卡片跳转基址
    link_base_url = Column(
        String(300), comment="业务跳转链接前缀，如 https://pms.example.com"
    )

    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")


class FeishuSendLog(Base, TimestampMixin):
    """飞书消息发送记录（脱敏，不含明文 secret）。"""

    __tablename__ = "feishu_send_logs"
    __table_args__ = (
        Index("ix_feishu_send_logs_tenant_created", "tenant_id", "created_at"),
        Index("ix_feishu_send_logs_scenario", "tenant_id", "scenario"),
        {"comment": "飞书消息发送日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    scenario = Column(
        String(40),
        nullable=False,
        comment="场景 approval_todo/project_overdue/acceptance_payment/ipo_control/test",
    )
    channel = Column(String(20), nullable=False, default="webhook", comment="发送通道")
    dry_run = Column(Boolean, nullable=False, default=False, comment="是否仅预览")
    success = Column(Boolean, nullable=False, default=False, comment="是否成功")
    http_status = Column(Integer, comment="HTTP 响应码")
    response_code = Column(String(40), comment="飞书业务码")
    error_message = Column(String(500), comment="错误摘要（脱敏）")
    title = Column(String(200), comment="卡片标题")
    payload_preview = Column(Text, comment="卡片 JSON 预览（脱敏）")
    target_masked = Column(String(200), comment="目标地址掩码")
    retry_count = Column(Integer, nullable=False, default=0, comment="重试次数")
    duration_ms = Column(Integer, comment="耗时毫秒")
    triggered_by = Column(Integer, ForeignKey("users.id"), comment="触发人")
    source_type = Column(String(50), comment="业务来源类型")
    source_id = Column(String(64), comment="业务来源ID")
    sent_at = Column(DateTime, comment="实际发送时间")
