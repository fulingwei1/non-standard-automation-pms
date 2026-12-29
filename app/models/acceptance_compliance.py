# -*- coding: utf-8 -*-
"""验收合规存证与带条件验收尾款管控模型（北交所 IPO 收入截止性）。"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class AcceptanceComplianceEvidence(Base, TimestampMixin):
    """验收时间链与盖章件防篡改存证。"""

    __tablename__ = "acceptance_compliance_evidences"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "acceptance_order_id",
            name="uq_ace_tenant_order",
        ),
        Index("ix_ace_tenant_uploaded", "tenant_id", "uploaded_at"),
        Index("ix_ace_tenant_risk", "tenant_id", "risk_flag"),
        {"comment": "验收防倒签与盖章件存证"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    acceptance_order_id = Column(
        Integer, nullable=False, comment="验收单ID（逻辑关联 acceptance_orders）"
    )
    project_id = Column(Integer, nullable=True, comment="项目ID")
    order_no = Column(String(50), nullable=True, comment="验收单号快照")

    shipped_at = Column(Date, nullable=True, comment="发货日期")
    logistics_signed_at = Column(Date, nullable=True, comment="物流签收日期")
    sat_completed_at = Column(Date, nullable=True, comment="现场SAT完成日期")
    customer_accepted_at = Column(Date, nullable=True, comment="客户签署终验日期")
    uploaded_at = Column(DateTime, nullable=False, comment="系统上传时间")

    document_sha256 = Column(String(64), nullable=True, comment="盖章件SHA-256")
    original_filename = Column(String(255), nullable=True, comment="原始文件名")
    file_size_bytes = Column(Integer, nullable=True, comment="文件字节数")
    storage_path = Column(String(500), nullable=True, comment="存储相对路径")

    risk_flag = Column(
        String(40),
        nullable=True,
        comment="风险标记，如 CUTOFF_RISK_WARNING",
    )
    cutoff_delay_days = Column(
        Integer, nullable=True, comment="签署日至上传日延迟天数"
    )
    finance_review_note = Column(
        Text, nullable=True, comment="财务复核说明（跨期风险必填）"
    )
    timeline_valid = Column(
        Boolean, nullable=False, default=True, comment="时间链是否通过硬校验"
    )
    created_by = Column(Integer, nullable=True, comment="创建人用户ID")


class ConditionalAcceptanceRelease(Base, TimestampMixin):
    """带条件验收尾款/质保金释放管控。"""

    __tablename__ = "conditional_acceptance_releases"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "acceptance_order_id",
            name="uq_car_tenant_order",
        ),
        Index("ix_car_tenant_status", "tenant_id", "release_status"),
        {"comment": "带条件验收尾款管控"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    acceptance_order_id = Column(
        Integer, nullable=False, comment="验收单ID（逻辑关联 acceptance_orders）"
    )
    project_id = Column(Integer, nullable=True, comment="项目ID")
    acceptance_mode = Column(
        String(32),
        nullable=False,
        default="UNCONDITIONAL",
        comment="UNCONDITIONAL / CONDITIONAL",
    )
    withheld_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="暂扣尾款/质保金金额"
    )
    withheld_ratio = Column(
        Numeric(8, 4), nullable=True, comment="暂扣比例（0-1）"
    )
    planned_release_date = Column(Date, nullable=True, comment="计划释放日期")
    release_status = Column(
        String(32),
        nullable=False,
        default="WITHHELD",
        comment="WITHHELD / READY_FOR_RELEASE / RELEASED / BLOCKED",
    )
    unlock_note = Column(Text, nullable=True, comment="解锁说明")
    unlocked_at = Column(DateTime, nullable=True, comment="自动解锁时间")
    created_by = Column(Integer, nullable=True, comment="创建人用户ID")

    items = relationship(
        "ConditionalAcceptanceItem",
        back_populates="release",
        cascade="all, delete-orphan",
    )


class ConditionalAcceptanceItem(Base, TimestampMixin):
    """带条件验收遗留整改项明细。"""

    __tablename__ = "conditional_acceptance_items"
    __table_args__ = (
        Index("ix_cai_tenant_release", "tenant_id", "release_id"),
        Index("ix_cai_status", "tenant_id", "status"),
        {"comment": "带条件验收遗留整改项"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    release_id = Column(
        Integer,
        ForeignKey("conditional_acceptance_releases.id"),
        nullable=False,
        comment="尾款管控记录ID",
    )
    title = Column(String(200), nullable=False, comment="遗留项标题")
    description = Column(Text, nullable=True, comment="描述")
    owner_user_id = Column(Integer, nullable=True, comment="责任人用户ID")
    owner_name = Column(String(100), nullable=True, comment="责任人姓名快照")
    due_date = Column(Date, nullable=True, comment="整改截止日")
    is_blocking = Column(
        Boolean, nullable=False, default=True, comment="是否阻塞尾款释放"
    )
    status = Column(
        String(32),
        nullable=False,
        default="OPEN",
        comment="OPEN / IN_PROGRESS / CLOSED / VERIFIED",
    )
    customer_confirm_sha256 = Column(
        String(64), nullable=True, comment="客户确认附件SHA-256"
    )
    customer_confirm_filename = Column(
        String(255), nullable=True, comment="客户确认附件文件名"
    )
    closed_at = Column(DateTime, nullable=True, comment="关闭时间")

    release = relationship(
        "ConditionalAcceptanceRelease", back_populates="items"
    )


class AcceptanceComplianceAuditLog(Base, TimestampMixin):
    """验收合规高危审计流水。"""

    __tablename__ = "acceptance_compliance_audit_logs"
    __table_args__ = (
        Index("ix_acal_tenant_created", "tenant_id", "created_at"),
        {"comment": "验收合规高危审计日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    acceptance_order_id = Column(Integer, nullable=True, comment="验收单ID")
    release_id = Column(Integer, nullable=True, comment="尾款管控ID")
    actor_id = Column(Integer, nullable=True, comment="操作人用户ID")
    event_type = Column(String(64), nullable=False, comment="事件类型")
    severity = Column(
        String(16), nullable=False, default="INFO", comment="INFO/WARNING/CRITICAL"
    )
    message = Column(Text, nullable=False, comment="事件说明")
    detail_json = Column(Text, nullable=True, comment="结构化明细JSON")
