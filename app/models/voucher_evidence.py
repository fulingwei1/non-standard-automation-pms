# -*- coding: utf-8 -*-
"""财务凭证 ↔ 外部原始证据勾稽台账。

解决 ERP 只自动生成凭证、不管凭证与银行回单/发票/物流签收/验收单
等外部证据是否一致的 IPO 核查缺口。
"""

from sqlalchemy import (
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


class VoucherExternalEvidence(Base, TimestampMixin):
    """外部原始证据台账。"""

    __tablename__ = "voucher_external_evidences"
    __table_args__ = (
        UniqueConstraint("tenant_id", "evidence_no", name="uq_vee_evidence_no"),
        Index("ix_vee_tenant_type", "tenant_id", "evidence_type"),
        Index("ix_vee_tenant_ref", "tenant_id", "external_ref_no"),
        Index("ix_vee_tenant_period", "tenant_id", "period"),
        {"comment": "凭证外部原始证据台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    evidence_no = Column(String(50), nullable=False, comment="证据内部编号")
    evidence_type = Column(
        String(32),
        nullable=False,
        comment="BANK_RECEIPT/INVOICE/LOGISTICS_SIGN/ACCEPTANCE_CERT/CONTRACT",
    )
    external_ref_no = Column(String(100), nullable=False, comment="外部证据编号")
    counterparty_name = Column(String(200), comment="对方主体名称")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="证据金额")
    evidence_date = Column(Date, nullable=False, comment="证据日期(回单/签章/开票日)")
    period = Column(String(7), comment="会计期间 YYYY-MM")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="关联项目")
    project_code = Column(String(32), comment="项目编码")
    source_system = Column(
        String(32),
        nullable=False,
        default="MANUAL",
        comment="IMPORT/SHIPMENT/ACCEPTANCE/CONTRACT/INVOICE/MANUAL",
    )
    source_ref_table = Column(String(64), comment="来源表名")
    source_ref_id = Column(Integer, comment="来源记录ID")
    attachment_url = Column(String(500), comment="附件链接")
    attachment_no = Column(String(100), comment="附件编号留痕")
    meta_json = Column(Text, comment="扩展元数据JSON")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    matches = relationship("VoucherEvidenceMatch", back_populates="evidence")


class VoucherEvidenceMatch(Base, TimestampMixin):
    """凭证与外部证据勾稽结果（含缺证红灯）。"""

    __tablename__ = "voucher_evidence_matches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "match_no", name="uq_vem_match_no"),
        Index("ix_vem_tenant_status", "tenant_id", "status"),
        Index("ix_vem_tenant_period", "tenant_id", "period"),
        Index("ix_vem_tenant_flag", "tenant_id", "primary_red_flag"),
        Index("ix_vem_tenant_voucher", "tenant_id", "voucher_no"),
        Index("ix_vem_tenant_evidence", "tenant_id", "evidence_id"),
        {"comment": "凭证外部证据勾稽结果"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    match_no = Column(String(50), nullable=False, comment="勾稽单号")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    gl_voucher_id = Column(
        Integer, ForeignKey("gl_vouchers.id"), comment="关联总账凭证ID"
    )
    voucher_no = Column(String(50), nullable=False, comment="凭证号")
    voucher_type = Column(
        String(32),
        nullable=False,
        comment="REVENUE/RECEIPT/COST_PAYMENT/RD_EXPENSE",
    )
    voucher_date = Column(Date, nullable=False, comment="凭证记账日期")
    voucher_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="凭证金额")
    voucher_counterparty = Column(String(200), comment="凭证往来主体")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="关联项目")
    project_code = Column(String(32), comment="项目编码")
    evidence_id = Column(
        Integer,
        ForeignKey("voucher_external_evidences.id"),
        comment="主关联证据ID",
    )
    evidence_ids_json = Column(Text, comment="关联证据ID列表JSON")
    red_flag_types_json = Column(Text, comment="红灯类型列表JSON")
    primary_red_flag = Column(
        String(40),
        comment="MISSING_EVIDENCE/AMOUNT_MISMATCH/DATE_ANOMALY/"
        "COUNTERPARTY_MISMATCH/DUPLICATE_EVIDENCE/null=绿",
    )
    amount_variance = Column(Numeric(14, 2), nullable=False, default=0, comment="金额差异")
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/CLEARED/REMEDIATION/MANUALLY_VERIFIED",
    )
    resolution_action = Column(
        String(32), comment="SUPPLEMENT/MANUAL_CLEAR/REMEDIATE"
    )
    resolution_note = Column(Text, comment="处理说明")
    resolved_by = Column(Integer, ForeignKey("users.id"), comment="处理人")
    resolved_at = Column(DateTime, comment="处理时间")
    audit_log_json = Column(Text, comment="审计日志JSON数组")
    matched_at = Column(DateTime, comment="勾稽时间")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    evidence = relationship("VoucherExternalEvidence", back_populates="matches")
