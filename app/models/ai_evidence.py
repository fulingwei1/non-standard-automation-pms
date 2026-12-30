# -*- coding: utf-8 -*-
"""AI 文档识别与证据关联模型。"""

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


class AiEvidenceDocument(Base, TimestampMixin):
    """外部证据原件及结构化抽取结果。"""

    __tablename__ = "ai_evidence_documents"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "file_sha256",
            name="uq_ai_evidence_tenant_sha256",
        ),
        Index("ix_ai_evidence_tenant_status", "tenant_id", "status"),
        Index("ix_ai_evidence_tenant_doc_type", "tenant_id", "doc_type"),
        Index("ix_ai_evidence_tenant_conflict", "tenant_id", "has_conflict"),
        Index("ix_ai_evidence_tenant_project", "tenant_id", "project_id"),
        {"comment": "AI证据原件与抽取结果"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    doc_type = Column(
        String(32),
        nullable=False,
        default="UNKNOWN",
        comment="CONTRACT/ACCEPTANCE/LOGISTICS_RECEIPT/BANK_RECEIPT/INVOICE/UNKNOWN",
    )
    status = Column(
        String(32),
        nullable=False,
        default="PENDING_REVIEW",
        comment="UPLOADED/EXTRACTED/PENDING_REVIEW/LINKED/ARCHIVED",
    )
    original_filename = Column(String(255), nullable=False, comment="原始文件名")
    mime_type = Column(String(100), nullable=True, comment="MIME类型")
    file_size_bytes = Column(Integer, nullable=False, default=0, comment="文件字节数")
    file_sha256 = Column(String(64), nullable=False, comment="SHA-256")
    storage_path = Column(String(500), nullable=False, comment="存储相对路径")
    uploaded_by = Column(Integer, nullable=True, comment="上传人用户ID")
    uploaded_at = Column(DateTime, nullable=False, comment="上传时间")

    doc_no = Column(String(100), nullable=True, comment="单据号")
    counterparty_name = Column(String(200), nullable=True, comment="对方主体名称")
    amount = Column(Numeric(14, 2), nullable=True, comment="金额")
    doc_date = Column(Date, nullable=True, comment="单据日期")
    has_seal_or_signature = Column(
        String(16),
        nullable=False,
        default="UNKNOWN",
        comment="YES/NO/UNKNOWN",
    )
    confidence = Column(
        Numeric(5, 4), nullable=False, default=0, comment="抽取置信度0-1"
    )
    extracted_fields_json = Column(Text, nullable=True, comment="完整抽取明细JSON")
    ai_snapshot_json = Column(Text, nullable=True, comment="原始AI抽取快照JSON")
    extractor_provider = Column(
        String(64), nullable=True, comment="抽取器名称 rule_fallback/vision_llm"
    )
    source_text = Column(Text, nullable=True, comment="OCR/文本层原文快照")

    project_id = Column(Integer, nullable=True, comment="挂接项目ID")
    has_conflict = Column(
        Boolean, nullable=False, default=False, comment="是否存在合规红灯"
    )
    conflict_codes_json = Column(Text, nullable=True, comment="红灯码列表JSON")
    review_note = Column(Text, nullable=True, comment="人工复核说明")
    reviewed_by = Column(Integer, nullable=True, comment="复核人")
    reviewed_at = Column(DateTime, nullable=True, comment="复核时间")

    links = relationship(
        "AiEvidenceLink",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    audit_logs = relationship(
        "AiEvidenceAuditLog",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class AiEvidenceLink(Base, TimestampMixin):
    """证据原件与业务单据关联。"""

    __tablename__ = "ai_evidence_links"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "document_id",
            "target_type",
            "target_id",
            name="uq_ai_evidence_link_target",
        ),
        Index("ix_ai_evidence_link_tenant_doc", "tenant_id", "document_id"),
        Index("ix_ai_evidence_link_tenant_target", "tenant_id", "target_type", "target_id"),
        {"comment": "AI证据业务关联"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    document_id = Column(
        Integer,
        ForeignKey("ai_evidence_documents.id"),
        nullable=False,
        comment="证据原件ID",
    )
    project_id = Column(Integer, nullable=True, comment="关联项目ID")
    target_type = Column(
        String(40),
        nullable=False,
        comment="PROJECT/CONTRACT/ACCEPTANCE/SHIPMENT/INVOICE/PAYMENT",
    )
    target_id = Column(Integer, nullable=False, comment="业务单据ID")
    target_ref = Column(String(100), nullable=True, comment="业务单据号快照")
    match_score = Column(
        Numeric(5, 4), nullable=False, default=0, comment="匹配分数0-1"
    )
    match_reasons_json = Column(Text, nullable=True, comment="命中原因JSON")
    link_status = Column(
        String(24),
        nullable=False,
        default="CANDIDATE",
        comment="AUTO_MATCHED/CANDIDATE/CONFIRMED/REJECTED",
    )
    confirmed_by = Column(Integer, nullable=True, comment="确认人")
    confirmed_at = Column(DateTime, nullable=True, comment="确认时间")

    document = relationship("AiEvidenceDocument", back_populates="links")


class AiEvidenceAuditLog(Base, TimestampMixin):
    """AI证据操作与人工修正审计。"""

    __tablename__ = "ai_evidence_audit_logs"
    __table_args__ = (
        Index("ix_ai_evidence_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_ai_evidence_audit_doc", "tenant_id", "document_id"),
        {"comment": "AI证据审计日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    document_id = Column(
        Integer,
        ForeignKey("ai_evidence_documents.id"),
        nullable=True,
        comment="证据原件ID",
    )
    actor_id = Column(Integer, nullable=True, comment="操作人用户ID")
    event_type = Column(String(64), nullable=False, comment="事件类型")
    field_name = Column(String(64), nullable=True, comment="修正字段名")
    old_value = Column(Text, nullable=True, comment="修正前值")
    new_value = Column(Text, nullable=True, comment="修正后值")
    message = Column(Text, nullable=False, comment="事件说明")
    detail_json = Column(Text, nullable=True, comment="结构化明细JSON")

    document = relationship("AiEvidenceDocument", back_populates="audit_logs")
