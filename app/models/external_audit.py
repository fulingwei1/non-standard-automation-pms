# -*- coding: utf-8 -*-
"""外部中介（券商/会计师/律师）只读审计授权与访问日志。"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from app.models.base import Base, TimestampMixin


class ExternalAuditGrant(Base, TimestampMixin):
    """按租户签发的外部审计只读授权。"""

    __tablename__ = "external_audit_grants"
    __table_args__ = (
        UniqueConstraint("tenant_id", "grant_no", name="uq_eag_tenant_grant_no"),
        UniqueConstraint("token_hash", name="uq_eag_token_hash"),
        Index("ix_eag_tenant_status", "tenant_id", "status"),
        Index("ix_eag_tenant_expires", "tenant_id", "expires_at"),
        {"comment": "外部审计只读授权"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    grant_no = Column(String(32), nullable=False, comment="授权编号")
    org_name = Column(String(200), nullable=False, comment="机构名称")
    intermediary_type = Column(
        String(16),
        nullable=False,
        comment="BROKER/CPA/LAWYER/OTHER",
    )
    visitor_name = Column(String(100), nullable=False, comment="访客姓名")
    visitor_email = Column(String(200), nullable=False, comment="访客邮箱")
    scopes_json = Column(
        Text,
        nullable=False,
        comment='核查范围 JSON，如 ["revenue","inventory"]',
    )
    effective_at = Column(DateTime, nullable=False, comment="生效时间")
    expires_at = Column(DateTime, nullable=False, comment="到期时间")
    mask_level = Column(
        String(16),
        nullable=False,
        default="STANDARD",
        comment="STANDARD/STRICT/NONE",
    )
    watermark_template = Column(
        String(500),
        nullable=True,
        comment="水印文本模板，支持 {org}/{visitor}/{date}/{grant_no}",
    )
    status = Column(
        String(16),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE/REVOKED/EXPIRED",
    )
    token_hash = Column(
        String(64), nullable=False, comment="授权令牌 SHA-256（不明文存储）"
    )
    token_prefix = Column(
        String(12), nullable=True, comment="令牌前缀（便于识别，不含完整令牌）"
    )
    issued_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="签发人")
    revoked_at = Column(DateTime, nullable=True, comment="吊销时间")
    revoked_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="吊销人")
    revoke_reason = Column(String(500), nullable=True, comment="吊销原因")
    remark = Column(String(600), nullable=True, comment="备注")


class ExternalAuditAccessLog(Base):
    """外部审计查阅/下载/导出访问审计日志。"""

    __tablename__ = "external_audit_access_logs"
    __table_args__ = (
        Index("ix_eal_tenant_created", "tenant_id", "created_at"),
        Index("ix_eal_tenant_grant", "tenant_id", "grant_id"),
        Index("ix_eal_tenant_blocked", "tenant_id", "blocked"),
        Index("ix_eal_tenant_action", "tenant_id", "action"),
        {"comment": "外部审计访问日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    grant_id = Column(
        Integer,
        ForeignKey("external_audit_grants.id"),
        nullable=True,
        comment="授权ID（令牌无效时可为 null）",
    )
    grant_no = Column(String(32), nullable=True, comment="授权编号快照")
    org_name = Column(String(200), nullable=True, comment="机构名称快照")
    visitor_name = Column(String(100), nullable=True, comment="访客姓名快照")
    action = Column(
        String(32),
        nullable=False,
        comment="VIEW/DOWNLOAD/EXPORT/WRITE_BLOCKED/SCOPE_BLOCKED/AUTH_BLOCKED",
    )
    target_module = Column(String(64), nullable=True, comment="目标模块/范围")
    target_path = Column(String(500), nullable=True, comment="目标路径")
    http_method = Column(String(16), nullable=True, comment="HTTP 方法")
    client_ip = Column(String(64), nullable=True, comment="客户端 IP")
    user_agent = Column(String(500), nullable=True, comment="User-Agent")
    mask_level = Column(String(16), nullable=True, comment="当时脱敏级别")
    blocked = Column(Boolean, nullable=False, default=False, comment="是否被拦截")
    block_reason = Column(String(300), nullable=True, comment="拦截原因")
    detail_json = Column(Text, nullable=True, comment="附加明细 JSON")
    created_at = Column(DateTime, nullable=False, comment="时间戳")
