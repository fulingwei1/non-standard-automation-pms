# -*- coding: utf-8 -*-
"""
北交所 IPO 内控：关联方及关联交易管控 + 母子公司资金往来红线（ZG-123~129、ZG-157）
"""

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


class RelatedParty(Base, TimestampMixin):
    """关联方名录主数据（多租户隔离）"""

    __tablename__ = "related_parties"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "unified_social_credit_code", name="uq_related_party_uscc"
        ),
        Index("ix_related_parties_tenant_status", "tenant_id", "status"),
        Index("ix_related_parties_tenant_name", "tenant_id", "party_name"),
        {"comment": "关联方名录主数据"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    party_name = Column(String(200), nullable=False, comment="关联方名称")
    unified_social_credit_code = Column(
        String(32), nullable=True, comment="统一社会信用代码"
    )
    # 控股股东/实控人/董监高及近亲属/控制或参股企业/母子公司/其他
    relation_type = Column(String(50), nullable=False, comment="关联关系类型")
    recognition_date = Column(Date, nullable=False, comment="认定日期")
    # ACTIVE / INACTIVE
    status = Column(String(20), nullable=False, default="ACTIVE", comment="生效/失效状态")
    penetration_note = Column(
        Text, nullable=True, comment="穿透持股或任职说明"
    )
    mapped_customer_id = Column(Integer, nullable=True, comment="关联客户ID映射")
    mapped_supplier_id = Column(Integer, nullable=True, comment="关联供应商ID映射")
    is_controlling_shareholder = Column(
        Boolean, default=False, comment="是否控股股东/实控人及其关联方"
    )
    remark = Column(Text, nullable=True, comment="备注")

    reviews = relationship("RelatedPartyReview", back_populates="related_party")
    transactions = relationship(
        "RelatedPartyTransaction", back_populates="related_party"
    )
    audit_logs = relationship("RelatedPartyAuditLog", back_populates="related_party")


class RelatedPartyReview(Base, TimestampMixin):
    """年度/季度关联方清单复核记录"""

    __tablename__ = "related_party_reviews"
    __table_args__ = (
        Index("ix_rp_reviews_tenant_period", "tenant_id", "review_year", "review_period"),
        {"comment": "关联方清单复核记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    related_party_id = Column(
        Integer, ForeignKey("related_parties.id"), nullable=False, comment="关联方ID"
    )
    review_year = Column(Integer, nullable=False, comment="复核年度")
    # ANNUAL / Q1 / Q2 / Q3 / Q4
    review_period = Column(String(20), nullable=False, comment="复核周期")
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="复核人")
    review_date = Column(Date, nullable=False, comment="复核日期")
    # CONFIRMED / ADJUSTED / REMOVED
    review_result = Column(String(30), nullable=False, comment="复核结论")
    findings = Column(Text, nullable=True, comment="复核发现")

    related_party = relationship("RelatedParty", back_populates="reviews")


class RelatedPartyAuditLog(Base, TimestampMixin):
    """关联方历史变更审计日志"""

    __tablename__ = "related_party_audit_logs"
    __table_args__ = (
        Index("ix_rp_audit_tenant_party", "tenant_id", "related_party_id"),
        {"comment": "关联方变更审计日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    related_party_id = Column(
        Integer, ForeignKey("related_parties.id"), nullable=True, comment="关联方ID"
    )
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="操作人")
    action = Column(String(40), nullable=False, comment="动作：CREATE/UPDATE/DEACTIVATE")
    before_snapshot = Column(Text, nullable=True, comment="变更前快照JSON")
    after_snapshot = Column(Text, nullable=True, comment="变更后快照JSON")
    note = Column(String(500), nullable=True, comment="说明")

    related_party = relationship("RelatedParty", back_populates="audit_logs")


class RelatedPartyTransaction(Base, TimestampMixin):
    """关联交易台账（公允性比对与分级审批门禁）"""

    __tablename__ = "related_party_transactions"
    __table_args__ = (
        Index("ix_rpt_tenant_status", "tenant_id", "status"),
        Index("ix_rpt_tenant_type", "tenant_id", "transaction_type"),
        Index("ix_rpt_tenant_party", "tenant_id", "related_party_id"),
        {"comment": "关联交易台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    related_party_id = Column(
        Integer, ForeignKey("related_parties.id"), nullable=False, comment="关联方ID"
    )
    # 关联销售/关联采购/关联租赁/关联担保/费用代付分摊/关联拆借
    transaction_type = Column(String(50), nullable=False, comment="交易类型")
    contract_no = Column(String(100), nullable=True, comment="合同号")
    amount_tax_incl = Column(Numeric(14, 2), nullable=False, comment="含税金额")
    amount_tax_excl = Column(Numeric(14, 2), nullable=False, comment="未税金额")
    # 市场公开价/第三方可比价/成本加成率
    pricing_basis = Column(String(50), nullable=False, comment="定价依据")
    comparable_avg_price = Column(
        Numeric(14, 2), nullable=True, comment="可比非关联交易均价"
    )
    price_variance_pct = Column(
        Numeric(8, 4), nullable=True, comment="价格偏差率百分比"
    )
    transaction_date = Column(Date, nullable=False, comment="交易日期")
    # DRAFT / PENDING_APPROVAL / APPROVED / SETTLED / REJECTED / BLOCKED
    status = Column(String(30), nullable=False, default="DRAFT", comment="状态")
    # NONE / CFO / BOARD / SHAREHOLDERS
    approval_level = Column(
        String(30), nullable=False, default="NONE", comment="分级审批层级"
    )
    requires_graded_approval = Column(
        Boolean, default=False, comment="是否强制分级审批"
    )
    recused_approvers = Column(
        Text, nullable=True, comment="回避表决记录JSON"
    )
    approval_passed = Column(Boolean, default=False, comment="分级审批是否通过")
    settled = Column(Boolean, default=False, comment="是否已结算")
    remark = Column(Text, nullable=True, comment="备注")

    related_party = relationship("RelatedParty", back_populates="transactions")


class IntercompanyFundLedger(Base, TimestampMixin):
    """母子公司资金往来台账"""

    __tablename__ = "intercompany_fund_ledgers"
    __table_args__ = (
        Index("ix_icf_tenant_status", "tenant_id", "status"),
        Index("ix_icf_tenant_entities", "tenant_id", "from_entity", "to_entity"),
        {"comment": "母子公司资金往来台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    # 母公司/金凯博电子/金凯博自动化/费思泰克/新金玖/博纳香港等
    from_entity = Column(String(100), nullable=False, comment="往来借出/付出主体")
    to_entity = Column(String(100), nullable=False, comment="往来借入/收入主体")
    # 内部采购/内部销售/代收代付/统借统还/费用分摊/资金拆借
    business_nature = Column(String(50), nullable=False, comment="业务性质")
    amount = Column(Numeric(14, 2), nullable=False, comment="发生额")
    settled_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="已清偿额"
    )
    balance = Column(Numeric(14, 2), nullable=False, comment="余额")
    start_date = Column(Date, nullable=False, comment="起息/发生日期")
    end_date = Column(Date, nullable=True, comment="约定清偿日期")
    interest_rate_note = Column(String(200), nullable=True, comment="利息计提标准")
    contract_attachment = Column(String(500), nullable=True, comment="合同/审批附件")
    related_party_id = Column(
        Integer, ForeignKey("related_parties.id"), nullable=True, comment="关联方ID"
    )
    is_non_operating = Column(
        Boolean, default=False, comment="是否非经营性资金占用"
    )
    # OPEN / PARTIAL / CLEARED / BLOCKED / OVERDUE
    status = Column(String(30), nullable=False, default="OPEN", comment="状态")
    remark = Column(Text, nullable=True, comment="备注")


class FundOccupationAlert(Base, TimestampMixin):
    """资金占用红线高危审计告警"""

    __tablename__ = "fund_occupation_alerts"
    __table_args__ = (
        Index("ix_foa_tenant_level", "tenant_id", "alert_level"),
        Index("ix_foa_tenant_ledger", "tenant_id", "ledger_id"),
        {"comment": "资金占用红线告警"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    ledger_id = Column(
        Integer,
        ForeignKey("intercompany_fund_ledgers.id"),
        nullable=True,
        comment="往来台账ID",
    )
    related_party_id = Column(
        Integer, ForeignKey("related_parties.id"), nullable=True, comment="关联方ID"
    )
    # HIGH / CRITICAL
    alert_level = Column(String(20), nullable=False, default="CRITICAL", comment="告警级别")
    alert_type = Column(String(50), nullable=False, comment="告警类型")
    message = Column(Text, nullable=False, comment="告警内容")
    blocked = Column(Boolean, default=True, comment="是否已阻断操作")
    acknowledged = Column(Boolean, default=False, comment="是否已确认")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="触发人")


class RelatedPartyControlConfig(Base, TimestampMixin):
    """关联交易公允性与金额门槛配置（按租户）"""

    __tablename__ = "related_party_control_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_rp_control_config_tenant"),
        {"comment": "关联交易管控阈值配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    price_variance_threshold_pct = Column(
        Numeric(8, 4),
        nullable=False,
        default=10,
        comment="公允性偏差率阈值（默认±10%）",
    )
    material_amount_threshold = Column(
        Numeric(14, 2),
        nullable=False,
        default=1000000,
        comment="重要关联交易金额门槛",
    )
    board_amount_threshold = Column(
        Numeric(14, 2),
        nullable=False,
        default=5000000,
        comment="董事会审议金额门槛",
    )
    shareholders_amount_threshold = Column(
        Numeric(14, 2),
        nullable=False,
        default=30000000,
        comment="股东大会审议金额门槛",
    )
