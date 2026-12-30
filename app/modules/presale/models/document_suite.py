# -*- coding: utf-8 -*-
"""售前五件套：技术协议 / 商务合同草稿 / 租户商务红线配置。"""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)

from app.models.base import Base, TimestampMixin


class PresaleTechnicalAgreement(Base, TimestampMixin):
    """技术协议草稿与版本。"""

    __tablename__ = "presale_technical_agreements"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    opportunity_id = Column(
        Integer, ForeignKey("opportunities.id"), nullable=False, comment="商机ID"
    )
    ticket_id = Column(
        Integer, ForeignKey("presale_support_ticket.id"), nullable=True, comment="售前工单ID"
    )
    flow_id = Column(
        Integer, ForeignKey("presale_flows.id"), nullable=True, comment="售前流程ID"
    )
    requirement_freeze_id = Column(
        Integer, ForeignKey("requirement_freezes.id"), nullable=True, comment="需求冻结ID"
    )
    proposal_id = Column(
        Integer, ForeignKey("presale_solution.id"), nullable=True, comment="技术方案ID"
    )
    solution_version = Column(String(40), nullable=True, comment="方案版本号/修订号")
    version_no = Column(Integer, nullable=False, default=1, comment="协议版本号")
    status = Column(
        String(32),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/IN_REVIEW/FINALIZED/OUT_OF_SYNC/SUPERSEDED",
    )
    title = Column(String(200), nullable=False, comment="协议标题")
    content = Column(JSON, nullable=False, default=dict, comment="结构化条款内容")
    source_snapshot = Column(JSON, nullable=False, default=dict, comment="上游来源快照")
    source_hash = Column(String(64), nullable=False, comment="上游版本哈希")
    sync_status = Column(
        String(32),
        nullable=False,
        default="IN_SYNC",
        comment="IN_SYNC/OUT_OF_SYNC",
    )
    out_of_sync_reasons = Column(JSON, nullable=True, comment="失步原因列表")
    acceptance_synced_at = Column(DateTime, nullable=True, comment="验收基线回写时间")
    acceptance_sync_ref = Column(JSON, nullable=True, comment="验收基线回写引用")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    finalized_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    finalized_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index(
            "idx_presale_tech_agree_opp",
            "tenant_id",
            "opportunity_id",
            "is_active",
        ),
        Index("idx_presale_tech_agree_status", "tenant_id", "status"),
        {"comment": "售前技术协议草稿与版本"},
    )


class PresaleContractDraft(Base, TimestampMixin):
    """商务合同自动拟定草稿。"""

    __tablename__ = "presale_contract_drafts"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    opportunity_id = Column(
        Integer, ForeignKey("opportunities.id"), nullable=False, comment="商机ID"
    )
    quote_id = Column(Integer, ForeignKey("quotes.id"), nullable=False, comment="报价单ID")
    quote_version_id = Column(
        Integer, ForeignKey("quote_versions.id"), nullable=True, comment="报价版本ID"
    )
    selected_tier = Column(String(32), nullable=True, comment="多档报价选定档位")
    technical_agreement_id = Column(
        Integer,
        ForeignKey("presale_technical_agreements.id"),
        nullable=True,
        comment="关联技术协议ID",
    )
    contract_template_id = Column(
        Integer, ForeignKey("contract_templates.id"), nullable=True, comment="合同模板ID"
    )
    formal_contract_id = Column(
        Integer, ForeignKey("contracts.id"), nullable=True, comment="转入正式合同ID"
    )
    version_no = Column(Integer, nullable=False, default=1, comment="草稿版本号")
    status = Column(
        String(32),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/IN_REVIEW/APPROVED/CONVERTED/OUT_OF_SYNC/SUPERSEDED",
    )
    title = Column(String(200), nullable=False, comment="合同草稿标题")
    content = Column(JSON, nullable=False, default=dict, comment="结构化合同内容")
    payment_plan = Column(JSON, nullable=False, default=list, comment="付款里程碑")
    redline_deviations = Column(JSON, nullable=False, default=list, comment="红线偏离项")
    has_blocking_deviation = Column(
        Boolean, nullable=False, default=False, comment="是否存在需特批偏离"
    )
    source_snapshot = Column(JSON, nullable=False, default=dict, comment="上游来源快照")
    source_hash = Column(String(64), nullable=False, comment="上游版本哈希")
    sync_status = Column(
        String(32),
        nullable=False,
        default="IN_SYNC",
        comment="IN_SYNC/OUT_OF_SYNC",
    )
    out_of_sync_reasons = Column(JSON, nullable=True, comment="失步原因列表")
    total_amount = Column(Numeric(14, 2), nullable=True, comment="含税总价")
    tax_rate = Column(Numeric(8, 4), nullable=True, comment="税率")
    gross_margin = Column(Numeric(8, 4), nullable=True, comment="毛利率%")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    converted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    converted_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index(
            "idx_presale_contract_draft_opp",
            "tenant_id",
            "opportunity_id",
            "is_active",
        ),
        Index("idx_presale_contract_draft_quote", "tenant_id", "quote_id"),
        {"comment": "售前商务合同自动拟定草稿"},
    )


class PresaleCommercialRedlineConfig(Base, TimestampMixin):
    """租户可配置的商务合同红线。"""

    __tablename__ = "presale_commercial_redline_configs"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    min_advance_ratio = Column(
        Numeric(8, 4), nullable=False, default=30, comment="预付款最低比例%"
    )
    min_pre_ship_collected_ratio = Column(
        Numeric(8, 4), nullable=False, default=70, comment="发货前累计收款最低比例%"
    )
    max_warranty_retention_ratio = Column(
        Numeric(8, 4), nullable=False, default=10, comment="质保金上限比例%"
    )
    max_warranty_months = Column(
        Integer, nullable=False, default=12, comment="质保期上限月数"
    )
    min_gross_margin = Column(
        Numeric(8, 4), nullable=False, default=15, comment="毛利率红线%"
    )
    max_penalty_ratio = Column(
        Numeric(8, 4), nullable=False, default=20, comment="违约金上限比例%"
    )
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_presale_commercial_redline_tenant"),
        {"comment": "售前商务合同红线配置"},
    )
