# -*- coding: utf-8 -*-
"""职责分离（SOD）与权限复核 ORM 模型。"""

from datetime import datetime

from sqlalchemy import (
    JSON,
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


class SodConflictRule(Base, TimestampMixin):
    """互斥权限规则。tenant_id 为空表示全局预置规则。"""

    __tablename__ = "sod_conflict_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID，空为全局预置")
    rule_code = Column(String(64), nullable=False, comment="规则编码")
    rule_name = Column(String(200), nullable=False, comment="规则名称")
    left_perm_codes = Column(JSON, nullable=False, comment="左侧互斥权限码列表")
    right_perm_codes = Column(JSON, nullable=False, comment="右侧互斥权限码列表")
    left_role_codes = Column(JSON, nullable=True, comment="左侧互斥角色码列表")
    right_role_codes = Column(JSON, nullable=True, comment="右侧互斥角色码列表")
    description = Column(Text, nullable=True, comment="规则说明")
    is_system = Column(Boolean, default=False, nullable=False, comment="是否系统预置")
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    severity = Column(String(20), default="HIGH", nullable=False, comment="严重级别")

    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_code", name="uk_sod_rule_tenant_code"),
        Index("idx_sod_rule_tenant", "tenant_id"),
        Index("idx_sod_rule_active", "is_active"),
    )


class SodExemptionRecord(Base):
    """SOD 特批豁免留痕。"""

    __tablename__ = "sod_exemption_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="被豁免用户ID")
    rule_id = Column(Integer, ForeignKey("sod_conflict_rules.id"), nullable=False, comment="规则ID")
    reason = Column(Text, nullable=False, comment="豁免原因")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="批准人用户ID")
    expires_at = Column(DateTime, nullable=True, comment="豁免到期时间")
    created_at = Column(DateTime, default=datetime.now, nullable=False, comment="创建时间")

    __table_args__ = (
        Index("idx_sod_exemption_user", "user_id"),
        Index("idx_sod_exemption_rule", "rule_id"),
        Index("idx_sod_exemption_tenant", "tenant_id"),
    )


class SodAccessReviewCampaign(Base, TimestampMixin):
    """季度/半年度权限复核任务。"""

    __tablename__ = "sod_access_review_campaigns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    period_type = Column(String(20), nullable=False, comment="周期类型 quarterly/semi_annual")
    period_label = Column(String(32), nullable=False, comment="周期标签，如 2026-Q4")
    status = Column(String(20), default="draft", nullable=False, comment="draft/in_progress/completed")
    started_at = Column(DateTime, nullable=True, comment="开始时间")
    due_at = Column(DateTime, nullable=True, comment="截止时间")
    completed_at = Column(DateTime, nullable=True, comment="完成时间")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人用户ID")

    __table_args__ = (
        Index("idx_sod_campaign_tenant", "tenant_id"),
        Index("idx_sod_campaign_status", "status"),
    )


class SodAccessReviewItem(Base, TimestampMixin):
    """权限复核清单项。"""

    __tablename__ = "sod_access_review_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(
        Integer, ForeignKey("sod_access_review_campaigns.id"), nullable=False, comment="复核任务ID"
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="被复核用户ID")
    role_ids = Column(JSON, nullable=True, comment="复核时角色ID快照")
    permission_codes = Column(JSON, nullable=True, comment="复核时权限码快照")
    sod_conflicts = Column(JSON, nullable=True, comment="检出的SOD冲突")
    status = Column(String(20), default="pending", nullable=False, comment="pending/confirmed/revoked")
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="复核人用户ID")
    reviewed_at = Column(DateTime, nullable=True, comment="复核时间")
    remark = Column(Text, nullable=True, comment="复核备注")

    __table_args__ = (
        Index("idx_sod_item_campaign", "campaign_id"),
        Index("idx_sod_item_user", "user_id"),
        Index("idx_sod_item_status", "status"),
    )


class SodHandoverAuditLog(Base):
    """离职交接审计日志。"""

    __tablename__ = "sod_handover_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    from_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="交出人用户ID")
    to_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="接收人用户ID")
    employee_id = Column(Integer, nullable=True, comment="离职员工ID")
    items_summary = Column(JSON, nullable=True, comment="交接事项摘要")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="操作人用户ID")
    created_at = Column(DateTime, default=datetime.now, nullable=False, comment="创建时间")

    __table_args__ = (
        Index("idx_sod_handover_tenant", "tenant_id"),
        Index("idx_sod_handover_from", "from_user_id"),
    )
