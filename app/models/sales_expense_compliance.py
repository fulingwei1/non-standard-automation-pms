# -*- coding: utf-8 -*-
"""销售费用合规审查模型（北交所 IPO 销售费用真实性/归属/反商业贿赂核查）。"""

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
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class SalesExpenseClaim(Base, TimestampMixin):
    """销售费用报销/申请单。"""

    __tablename__ = "sales_expense_claims"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    claim_no = Column(String(50), nullable=False, comment="费用单号")
    expense_type = Column(
        String(30),
        nullable=False,
        comment="费用类型：TRAVEL/ENTERTAINMENT/EXHIBITION/AFTERSALES_SUBSIDY/INTERMEDIARY",
    )
    expense_date = Column(Date, nullable=False, comment="费用发生日期")
    amount = Column(Numeric(14, 2), nullable=False, comment="报销金额")
    attendee_count = Column(Integer, nullable=True, comment="招待人数（含我方）")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, comment="关联项目ID"
    )
    customer_id = Column(
        Integer, ForeignKey("customers.id"), nullable=True, comment="关联客户ID"
    )
    project_code = Column(String(50), nullable=True, comment="项目编码冗余")
    customer_name = Column(String(200), nullable=True, comment="客户名称冗余")
    invoice_no = Column(String(100), nullable=True, comment="发票号码")
    has_travel_itinerary = Column(
        Boolean, default=False, nullable=False, comment="是否有出差行程"
    )
    has_travel_approval = Column(
        Boolean, default=False, nullable=False, comment="是否有出差审批佐证"
    )
    has_intermediary_contract = Column(
        Boolean, default=False, nullable=False, comment="居间费是否附合同"
    )
    has_service_delivery_evidence = Column(
        Boolean, default=False, nullable=False, comment="是否有服务交付证据"
    )
    purpose = Column(Text, nullable=True, comment="费用事由")
    exception_reason = Column(Text, nullable=True, comment="红线例外说明")
    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/SUBMITTED/ESCALATED/APPROVED/REJECTED",
    )
    has_redline = Column(Boolean, default=False, nullable=False, comment="是否触发红线")
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_remark = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    redline_hits = relationship(
        "SalesExpenseRedlineHit",
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="SalesExpenseRedlineHit.id",
    )
    audit_logs = relationship(
        "SalesExpenseAuditLog",
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="SalesExpenseAuditLog.id",
    )

    __table_args__ = (
        Index("uq_sec_claim_tenant_no", "tenant_id", "claim_no", unique=True),
        Index("idx_sec_claim_tenant", "tenant_id"),
        Index("idx_sec_claim_type", "expense_type"),
        Index("idx_sec_claim_status", "status"),
        Index("idx_sec_claim_date", "expense_date"),
        Index("idx_sec_claim_invoice", "tenant_id", "invoice_no"),
        Index("idx_sec_claim_customer_date", "tenant_id", "customer_id", "expense_date"),
        {"comment": "销售费用报销申请单"},
    )


class SalesExpenseRedlineHit(Base, TimestampMixin):
    """费用单触发的合规红线记录。"""

    __tablename__ = "sales_expense_redline_hits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    claim_id = Column(
        Integer, ForeignKey("sales_expense_claims.id"), nullable=False
    )
    rule_code = Column(String(50), nullable=False, comment="红线规则编码")
    severity = Column(String(20), nullable=False, default="BLOCK", comment="BLOCK/FLAG")
    message = Column(Text, nullable=False, comment="红线说明")
    threshold_value = Column(Numeric(14, 2), nullable=True)
    actual_value = Column(Numeric(14, 2), nullable=True)

    claim = relationship("SalesExpenseClaim", back_populates="redline_hits")

    __table_args__ = (
        Index("idx_sec_redline_claim", "claim_id"),
        Index("idx_sec_redline_tenant", "tenant_id"),
        Index("idx_sec_redline_rule", "rule_code"),
        {"comment": "销售费用合规红线命中"},
    )


class SalesExpenseAuditLog(Base, TimestampMixin):
    """不可变审计日志（禁止业务更新/删除）。"""

    __tablename__ = "sales_expense_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    claim_id = Column(
        Integer, ForeignKey("sales_expense_claims.id"), nullable=False
    )
    action = Column(String(40), nullable=False, comment="动作")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    actor_name = Column(String(100), nullable=True)
    detail = Column(Text, nullable=True)
    snapshot_json = Column(Text, nullable=True, comment="关键字段快照 JSON")

    claim = relationship("SalesExpenseClaim", back_populates="audit_logs")

    __table_args__ = (
        Index("idx_sec_audit_claim", "claim_id"),
        Index("idx_sec_audit_tenant", "tenant_id"),
        {"comment": "销售费用合规不可变审计日志"},
    )


class SalesExpenseComplianceRule(Base, TimestampMixin):
    """可配置合规红线阈值。"""

    __tablename__ = "sales_expense_compliance_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    rule_code = Column(String(50), nullable=False)
    rule_name = Column(String(100), nullable=False)
    threshold_amount = Column(Numeric(14, 2), nullable=True)
    threshold_count = Column(Integer, nullable=True)
    is_enabled = Column(Boolean, default=True, nullable=False)
    severity = Column(String(20), nullable=False, default="BLOCK")
    description = Column(Text, nullable=True)

    __table_args__ = (
        Index("uq_sec_rule_tenant_code", "tenant_id", "rule_code", unique=True),
        Index("idx_sec_rule_tenant", "tenant_id"),
        {"comment": "销售费用合规红线配置"},
    )
