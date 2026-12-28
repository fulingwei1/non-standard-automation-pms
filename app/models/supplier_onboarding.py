# -*- coding: utf-8 -*-
"""供应商准入、打样评审与合格供应商名录（AVL）模型。"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class SupplierOnboardingApplication(Base, TimestampMixin):
    """供应商准入申请单。"""

    __tablename__ = "supplier_onboarding_applications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    application_no = Column(String(40), nullable=False, comment="申请单号")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=True, comment="关联供应商")
    company_name = Column(String(200), nullable=False, comment="企业名称")
    uscc = Column(String(32), nullable=False, comment="统一社会信用代码")
    bank_name = Column(String(200), nullable=True, comment="开户行")
    bank_account = Column(String(64), nullable=True, comment="银行账号")
    main_category = Column(String(100), nullable=False, comment="主营品类")
    related_party_declared = Column(Boolean, nullable=False, default=False, comment="关联方声明")
    related_party_note = Column(Text, nullable=True, comment="关联方说明")
    status = Column(String(24), nullable=False, default="DRAFT", comment="申请状态")
    reject_reason = Column(Text, nullable=True, comment="驳回原因")
    submitted_at = Column(DateTime, nullable=True, comment="提交时间")
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="提交人")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")

    qualifications = relationship(
        "SupplierQualificationDoc",
        back_populates="application",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    sample_reviews = relationship(
        "SupplierSampleReview",
        back_populates="application",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    avl_entries = relationship(
        "SupplierAvlEntry",
        back_populates="application",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "application_no", name="uq_soa_tenant_app_no"),
        Index("ix_soa_tenant_status", "tenant_id", "status"),
        Index("ix_soa_tenant_uscc", "tenant_id", "uscc"),
        {"sqlite_autoincrement": True},
    )


class SupplierQualificationDoc(Base, TimestampMixin):
    """供应商资质文件。"""

    __tablename__ = "supplier_qualification_docs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    application_id = Column(
        Integer,
        ForeignKey("supplier_onboarding_applications.id"),
        nullable=False,
        comment="申请单ID",
    )
    doc_type = Column(String(40), nullable=False, comment="资质类型")
    doc_name = Column(String(200), nullable=False, comment="文件名称")
    file_url = Column(String(500), nullable=True, comment="文件地址")
    issue_date = Column(Date, nullable=True, comment="发证日期")
    expiry_date = Column(Date, nullable=True, comment="有效期至")
    is_required = Column(Boolean, nullable=False, default=True, comment="是否必传")
    remark = Column(String(500), nullable=True, comment="备注")

    application = relationship("SupplierOnboardingApplication", back_populates="qualifications")

    __table_args__ = (
        Index("ix_sqd_app", "application_id"),
        Index("ix_sqd_tenant_type", "tenant_id", "doc_type"),
        {"sqlite_autoincrement": True},
    )


class SupplierSampleReview(Base, TimestampMixin):
    """打样/试产三方会签评审。"""

    __tablename__ = "supplier_sample_reviews"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    application_id = Column(
        Integer,
        ForeignKey("supplier_onboarding_applications.id"),
        nullable=False,
        comment="申请单ID",
    )
    sample_batch_no = Column(String(40), nullable=False, comment="送样批次号")
    quality_result = Column(String(24), nullable=True, comment="品质结论")
    quality_comment = Column(Text, nullable=True, comment="品质意见")
    quality_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    quality_at = Column(DateTime, nullable=True)
    engineering_result = Column(String(24), nullable=True, comment="工程结论")
    engineering_comment = Column(Text, nullable=True, comment="工程意见")
    engineering_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    engineering_at = Column(DateTime, nullable=True)
    procurement_result = Column(String(24), nullable=True, comment="采购结论")
    procurement_comment = Column(Text, nullable=True, comment="采购意见")
    procurement_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    procurement_at = Column(DateTime, nullable=True)
    rectification_items = Column(Text, nullable=True, comment="整改项")
    status = Column(String(24), nullable=False, default="IN_PROGRESS", comment="评审状态")

    application = relationship("SupplierOnboardingApplication", back_populates="sample_reviews")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "application_id", "sample_batch_no", name="uq_ssr_batch"
        ),
        Index("ix_ssr_tenant_status", "tenant_id", "status"),
        {"sqlite_autoincrement": True},
    )


class SupplierAvlEntry(Base, TimestampMixin):
    """合格供应商名录（AVL）。"""

    __tablename__ = "supplier_avl_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商ID")
    application_id = Column(
        Integer,
        ForeignKey("supplier_onboarding_applications.id"),
        nullable=True,
        comment="来源申请单",
    )
    sample_review_id = Column(
        Integer,
        ForeignKey("supplier_sample_reviews.id"),
        nullable=True,
        comment="来源打样评审",
    )
    avl_no = Column(String(40), nullable=False, comment="准入编号")
    status = Column(String(24), nullable=False, default="PENDING", comment="AVL状态")
    effective_from = Column(Date, nullable=True, comment="生效日")
    effective_to = Column(Date, nullable=True, comment="失效日")
    next_review_date = Column(Date, nullable=True, comment="下次复审日")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="核准人")
    approved_at = Column(DateTime, nullable=True, comment="核准时间")
    status_reason = Column(Text, nullable=True, comment="状态变更原因")

    application = relationship("SupplierOnboardingApplication", back_populates="avl_entries")

    __table_args__ = (
        UniqueConstraint("tenant_id", "avl_no", name="uq_avl_tenant_no"),
        UniqueConstraint("tenant_id", "vendor_id", name="uq_avl_tenant_vendor"),
        Index("ix_avl_tenant_status", "tenant_id", "status"),
        {"sqlite_autoincrement": True},
    )


class SupplierOnboardingAuditLog(Base, TimestampMixin):
    """供应商准入全流程审计日志。"""

    __tablename__ = "supplier_onboarding_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    entity_type = Column(String(40), nullable=False, comment="实体类型")
    entity_id = Column(Integer, nullable=False, comment="实体ID")
    action = Column(String(40), nullable=False, comment="动作")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="操作人")
    detail = Column(Text, nullable=True, comment="详情JSON")

    __table_args__ = (
        Index("ix_soal_tenant_entity", "tenant_id", "entity_type", "entity_id"),
        {"sqlite_autoincrement": True},
    )
