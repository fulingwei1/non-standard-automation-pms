# -*- coding: utf-8 -*-
"""合同多部门会签、用印申请与盖章回传防篡改存证（独立命名空间）。"""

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


class CsgSealAsset(Base, TimestampMixin):
    """公司印章台账。"""

    __tablename__ = "csg_seal_assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "seal_code", name="uq_csg_seal_code"),
        Index("ix_csg_seal_tenant_status", "tenant_id", "status"),
        {"comment": "合同用印守卫-印章台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    seal_code = Column(String(40), nullable=False, comment="印章编码")
    seal_name = Column(String(100), nullable=False, comment="印章名称")
    seal_type = Column(
        String(32),
        nullable=False,
        comment="印章类型: COMPANY/CONTRACT/FINANCE/LEGAL_REP",
    )
    custodian_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="保管人")
    status = Column(
        String(24),
        nullable=False,
        default="IN_VAULT",
        comment="状态: IN_VAULT/CHECKED_OUT/SEALING/LOST/RETIRED",
    )
    location = Column(String(200), nullable=True, comment="存放位置")
    remark = Column(String(500), nullable=True, comment="备注")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")


class CsgContractCase(Base, TimestampMixin):
    """合同会签与用印门禁案件。"""

    __tablename__ = "csg_contract_cases"
    __table_args__ = (
        UniqueConstraint("tenant_id", "case_no", name="uq_csg_case_no"),
        Index("ix_csg_case_tenant_status", "tenant_id", "status"),
        {"comment": "合同用印守卫-会签案件"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    case_no = Column(String(40), nullable=False, comment="案件编号")
    contract_ref = Column(String(80), nullable=False, comment="合同/单据编号")
    contract_title = Column(String(200), nullable=False, comment="合同标题")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="合同金额")
    gross_margin_pct = Column(Numeric(8, 4), nullable=True, comment="毛利率百分比")
    is_non_standard = Column(Boolean, nullable=False, default=False, comment="是否非标定制")
    version_no = Column(Integer, nullable=False, default=1, comment="合同版本号")
    status = Column(
        String(32),
        nullable=False,
        default="DRAFT",
        comment="状态",
    )
    countersign_required = Column(Boolean, nullable=False, default=True, comment="是否需要会签")
    countersign_passed_at = Column(DateTime, nullable=True, comment="会签全部通过时间")
    approved_at = Column(DateTime, nullable=True, comment="审批通过时间")
    signed_date = Column(Date, nullable=True, comment="合同签署日期")
    backdate_risk = Column(Boolean, nullable=False, default=False, comment="倒签风险标记")
    dual_sign_due_at = Column(DateTime, nullable=True, comment="双签扫描件回传截止")
    dual_sign_overdue = Column(Boolean, nullable=False, default=False, comment="逾期未回传")
    archive_no = Column(String(80), nullable=True, comment="原件归档编号")
    archive_location = Column(String(200), nullable=True, comment="原件存放位置")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    remark = Column(Text, nullable=True, comment="备注")

    nodes = relationship(
        "CsgCountersignNode",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CsgCountersignNode.sequence",
    )
    applications = relationship(
        "CsgSealApplication",
        back_populates="case",
        cascade="all, delete-orphan",
    )
    evidences = relationship(
        "CsgEvidenceFile",
        back_populates="case",
        cascade="all, delete-orphan",
    )


class CsgCountersignNode(Base, TimestampMixin):
    """多部门会签节点。"""

    __tablename__ = "csg_countersign_nodes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "case_id", "node_type", "version_no", name="uq_csg_node_version"
        ),
        Index("ix_csg_node_case", "tenant_id", "case_id", "status"),
        {"comment": "合同用印守卫-会签节点"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    case_id = Column(
        Integer, ForeignKey("csg_contract_cases.id"), nullable=False, comment="案件ID"
    )
    node_type = Column(
        String(40),
        nullable=False,
        comment="节点: TECH_ENGINEERING/MARGIN_FINANCE/LEGAL_RISK/GM_FINAL",
    )
    sequence = Column(Integer, nullable=False, default=1, comment="顺序")
    required = Column(Boolean, nullable=False, default=True, comment="是否必过")
    auto_upgraded = Column(Boolean, nullable=False, default=False, comment="低毛利/超额自动升级")
    version_no = Column(Integer, nullable=False, default=1, comment="版本号")
    assignee_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/REJECTED/SKIPPED",
    )
    decision = Column(String(24), nullable=True, comment="结论: PASS/REJECT/REVISE")
    comment = Column(Text, nullable=True, comment="修改意见")
    decided_at = Column(DateTime, nullable=True, comment="签批时间戳")

    case = relationship("CsgContractCase", back_populates="nodes")


class CsgSealApplication(Base, TimestampMixin):
    """用印申请（强绑定已审批合同）。"""

    __tablename__ = "csg_seal_applications"
    __table_args__ = (
        UniqueConstraint("tenant_id", "application_no", name="uq_csg_seal_app_no"),
        Index("ix_csg_seal_app_status", "tenant_id", "status"),
        {"comment": "合同用印守卫-用印申请"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    application_no = Column(String(40), nullable=False, comment="申请单号")
    case_id = Column(
        Integer, ForeignKey("csg_contract_cases.id"), nullable=False, comment="案件ID"
    )
    seal_asset_id = Column(
        Integer, ForeignKey("csg_seal_assets.id"), nullable=False, comment="印章ID"
    )
    seal_type = Column(String(32), nullable=False, comment="印章类型")
    copies = Column(Integer, nullable=False, default=1, comment="用印份数")
    purpose = Column(String(500), nullable=False, comment="用印事由")
    take_out = Column(Boolean, nullable=False, default=False, comment="是否外带")
    take_out_destination = Column(String(200), nullable=True, comment="外带目的地")
    status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/REJECTED/REGISTERED/CANCELLED",
    )
    applicant_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="申请人")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    reject_reason = Column(String(500), nullable=True, comment="驳回原因")

    case = relationship("CsgContractCase", back_populates="applications")
    usage_logs = relationship(
        "CsgSealUsageLog",
        back_populates="application",
        cascade="all, delete-orphan",
    )


class CsgSealUsageLog(Base, TimestampMixin):
    """印章保管人用印登记。"""

    __tablename__ = "csg_seal_usage_logs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "anti_fake_serial", name="uq_csg_anti_fake"),
        Index("ix_csg_usage_app", "tenant_id", "application_id"),
        {"comment": "合同用印守卫-用印登记"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    application_id = Column(
        Integer, ForeignKey("csg_seal_applications.id"), nullable=False, comment="申请ID"
    )
    seal_asset_id = Column(
        Integer, ForeignKey("csg_seal_assets.id"), nullable=False, comment="印章ID"
    )
    used_at = Column(DateTime, nullable=False, comment="实际用印时间")
    used_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="用印人")
    custodian_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, comment="保管人登记人"
    )
    anti_fake_serial = Column(String(64), nullable=False, comment="防伪流水号")
    copies_used = Column(Integer, nullable=False, default=1, comment="实际用印份数")
    remark = Column(String(500), nullable=True, comment="备注")

    application = relationship("CsgSealApplication", back_populates="usage_logs")


class CsgEvidenceFile(Base, TimestampMixin):
    """合同正文/双签扫描件/验收单 SHA-256 存证。"""

    __tablename__ = "csg_evidence_files"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "case_id", "file_type", "version_no", name="uq_csg_evidence_ver"
        ),
        Index("ix_csg_evidence_hash", "tenant_id", "sha256_hex"),
        {"comment": "合同用印守卫-防篡改存证"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    case_id = Column(
        Integer, ForeignKey("csg_contract_cases.id"), nullable=False, comment="案件ID"
    )
    file_type = Column(
        String(32),
        nullable=False,
        comment="CONTRACT_BODY/DUAL_SIGN_SCAN/ACCEPTANCE",
    )
    file_name = Column(String(255), nullable=False, comment="文件名")
    sha256_hex = Column(String(64), nullable=False, comment="SHA-256 指纹")
    content_size = Column(Integer, nullable=False, default=0, comment="字节数")
    sealed_at = Column(DateTime, nullable=False, comment="固化时间戳")
    version_no = Column(Integer, nullable=False, default=1, comment="版本号")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="上传人")
    tampered = Column(Boolean, nullable=False, default=False, comment="校验失败标记")
    remark = Column(String(500), nullable=True, comment="备注")

    case = relationship("CsgContractCase", back_populates="evidences")


class CsgAuditEvent(Base, TimestampMixin):
    """审计底稿事件。"""

    __tablename__ = "csg_audit_events"
    __table_args__ = (
        Index("ix_csg_audit_tenant_case", "tenant_id", "case_id", "created_at"),
        {"comment": "合同用印守卫-审计事件"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    case_id = Column(Integer, ForeignKey("csg_contract_cases.id"), nullable=True, comment="案件ID")
    event_type = Column(String(48), nullable=False, comment="事件类型")
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="操作人")
    severity = Column(String(16), nullable=False, default="INFO", comment="INFO/WARN/CRITICAL")
    summary = Column(String(500), nullable=False, comment="摘要")
    detail_json = Column(Text, nullable=True, comment="详情 JSON")
