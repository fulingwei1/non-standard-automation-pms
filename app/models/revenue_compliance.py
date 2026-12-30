# -*- coding: utf-8 -*-
"""IPO 收入确认规则引擎、先备货后签合同治理与六单穿行底稿模型。"""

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

from app.models.base import Base, TimestampMixin


class RevenueRecognitionRule(Base, TimestampMixin):
    """收入确认规则配置（按合同/业务类型，CAS 14 多条件）。"""

    __tablename__ = "revenue_recognition_rules"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "rule_no",
            name="uq_rrr_tenant_rule_no",
        ),
        Index("ix_rrr_tenant_contract", "tenant_id", "contract_id"),
        Index("ix_rrr_tenant_mode", "tenant_id", "recognition_mode"),
        Index("ix_rrr_tenant_active", "tenant_id", "is_active"),
        {"comment": "收入确认规则配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    rule_no = Column(String(40), nullable=False, comment="规则编号")
    contract_id = Column(Integer, nullable=True, comment="合同ID（空=租户默认）")
    project_id = Column(Integer, nullable=True, comment="项目ID")
    business_type = Column(
        String(40),
        nullable=False,
        default="NON_STANDARD_EQUIPMENT",
        comment="业务类型",
    )
    recognition_mode = Column(
        String(40),
        nullable=False,
        default="FINAL_ACCEPTANCE",
        comment="FINAL_ACCEPTANCE/CUSTOMER_SIGN_OFF/MILESTONE/OVER_TIME",
    )
    # MILESTONE 履约义务拆分 JSON：[{"name":"设计","ratio":30},...]
    milestone_splits_json = Column(Text, nullable=True, comment="里程碑拆分比例JSON")
    # OVER_TIME 进度来源：PROJECT_PROGRESS / COST_INPUT
    over_time_basis = Column(
        String(40),
        nullable=True,
        default="PROJECT_PROGRESS",
        comment="履约进度确认口径",
    )
    amount_variance_threshold = Column(
        Numeric(8, 4),
        nullable=False,
        default=1.0,
        comment="金额偏差告警阈值(%)",
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    remark = Column(String(500), nullable=True, comment="备注")
    created_by = Column(Integer, nullable=True, comment="创建人")
    updated_by = Column(Integer, nullable=True, comment="更新人")


class RevenueRecognitionRecord(Base, TimestampMixin):
    """收入确认台账/单据。"""

    __tablename__ = "revenue_recognition_records"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "record_no",
            name="uq_rrrec_tenant_record_no",
        ),
        Index("ix_rrrec_tenant_contract", "tenant_id", "contract_id"),
        Index("ix_rrrec_tenant_project", "tenant_id", "project_id"),
        Index("ix_rrrec_tenant_status", "tenant_id", "status"),
        Index("ix_rrrec_tenant_recog_date", "tenant_id", "recognized_date"),
        Index("ix_rrrec_tenant_cutoff", "tenant_id", "cutoff_risk_flag"),
        {"comment": "收入确认台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    record_no = Column(String(40), nullable=False, comment="确认单号")
    rule_id = Column(Integer, nullable=True, comment="规则ID")
    contract_id = Column(Integer, nullable=False, comment="合同ID")
    project_id = Column(Integer, nullable=True, comment="项目ID")
    recognition_mode = Column(String(40), nullable=False, comment="确认模式")
    recognized_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="确认金额(不含税)"
    )
    recognized_amount_tax = Column(
        Numeric(14, 2), nullable=False, default=0, comment="确认税额"
    )
    recognized_amount_gross = Column(
        Numeric(14, 2), nullable=False, default=0, comment="确认含税金额"
    )
    recognized_date = Column(Date, nullable=False, comment="收入确认日")
    recognition_basis = Column(
        String(200), nullable=True, comment="确认依据说明"
    )
    milestone_name = Column(String(100), nullable=True, comment="里程碑名称")
    progress_pct = Column(
        Numeric(8, 4), nullable=True, comment="履约进度百分比"
    )
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/CONFIRMED/REVERSED/BLOCKED",
    )
    precondition_passed = Column(
        Boolean, nullable=False, default=False, comment="前置条件是否通过"
    )
    precondition_detail = Column(Text, nullable=True, comment="前置校验明细JSON")
    cutoff_risk_flag = Column(
        String(40), nullable=True, comment="截止性风险标记"
    )
    block_reason = Column(String(500), nullable=True, comment="拦截原因")
    voucher_batch_no = Column(
        String(40), nullable=True, comment="关联财务凭证批次号"
    )
    created_by = Column(Integer, nullable=True, comment="创建人")
    confirmed_by = Column(Integer, nullable=True, comment="确认人")
    confirmed_at = Column(DateTime, nullable=True, comment="确认时间")


class PreContractStockingRecord(Base, TimestampMixin):
    """无合同先备货/先发货特批与追踪台账。"""

    __tablename__ = "pre_contract_stocking_records"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "stocking_no",
            name="uq_pcs_tenant_stocking_no",
        ),
        Index("ix_pcs_tenant_project", "tenant_id", "project_id"),
        Index("ix_pcs_tenant_status", "tenant_id", "status"),
        Index("ix_pcs_tenant_due", "tenant_id", "expected_contract_date"),
        Index("ix_pcs_tenant_overdue", "tenant_id", "is_overdue"),
        {"comment": "先备货后签合同特批台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    stocking_no = Column(String(40), nullable=False, comment="特批单号")
    project_id = Column(Integer, nullable=True, comment="项目ID")
    opportunity_id = Column(Integer, nullable=True, comment="商机ID")
    contract_id = Column(
        Integer, nullable=True, comment="补签合同ID（可空，补签后回填）"
    )
    trigger_type = Column(
        String(40),
        nullable=False,
        default="STOCKING",
        comment="STOCKING/PRODUCTION/SHIPMENT",
    )
    trigger_ref = Column(String(100), nullable=True, comment="触发单据号")
    first_action_date = Column(
        Date, nullable=False, comment="首次备货/发货日"
    )
    estimated_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="预估金额"
    )
    special_reason = Column(Text, nullable=False, comment="特批原因")
    applicant_id = Column(Integer, nullable=False, comment="申请人")
    approver_id = Column(Integer, nullable=False, comment="审批人(≠申请人)")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    expected_contract_date = Column(
        Date, nullable=False, comment="预计补签截止日"
    )
    actual_contract_date = Column(Date, nullable=True, comment="实际补签合同日")
    days_to_contract = Column(
        Integer, nullable=True, comment="实际补签日-首次备货日天数"
    )
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/CONTRACTED/OVERDUE/CANCELLED",
    )
    is_overdue = Column(
        Boolean, nullable=False, default=False, comment="是否逾期未补签"
    )
    revenue_blocked = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="正式合同未补签前禁止收入确认",
    )
    remark = Column(String(500), nullable=True, comment="备注")
    created_by = Column(Integer, nullable=True, comment="创建人")
