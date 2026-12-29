# -*- coding: utf-8 -*-
"""
ECN 成本/交期/呆滞料联动影响评估模型

独立表设计，避免改动繁忙的 ecn 主表结构，兼容并行分支。
"""

from sqlalchemy import (
    JSON,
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

from app.models.base import Base, TimestampMixin


# 变更来源
CHANGE_ORIGIN_CUSTOMER = "CUSTOMER_REQUIREMENT"  # 客户需求变更
CHANGE_ORIGIN_DESIGN = "DESIGN_OPTIMIZATION"  # 设计优化
CHANGE_ORIGIN_MATERIAL = "MATERIAL_SUBSTITUTION"  # 物料替代
CHANGE_ORIGIN_FIELD = "FIELD_REWORK"  # 现场调试返工

# 呆滞料处置建议
DISPOSITION_RETURN = "RETURN_SUPPLIER"  # 退供应商
DISPOSITION_TRANSFER = "TRANSFER_STOCK"  # 通用件转库
DISPOSITION_SCRAP = "PROJECT_SCRAP"  # 项目报废
DISPOSITION_CUSTOMER = "CUSTOMER_PAID"  # 客户买单

# 客户签证状态
VISA_PENDING = "PENDING"
VISA_SUBMITTED = "SUBMITTED"
VISA_SIGNED = "SIGNED"
VISA_REJECTED = "REJECTED"
VISA_WAIVED = "WAIVED"


class EcnLinkedImpactAssessment(Base, TimestampMixin):
    """ECN 联动影响评估快照（成本 / 交期 / 呆滞料）"""

    __tablename__ = "ecn_linked_impact_assessments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    ecn_id = Column(Integer, ForeignKey("ecn.id"), nullable=False, comment="ECN ID")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")

    # 变更来源 / 责任 / 是否可追款
    change_origin = Column(
        String(40),
        comment="变更来源: CUSTOMER_REQUIREMENT/DESIGN_OPTIMIZATION/MATERIAL_SUBSTITUTION/FIELD_REWORK",
    )
    responsibility_party = Column(
        String(40),
        comment="责任归属: CUSTOMER/INTERNAL_DESIGN/INTERNAL_PROCESS/SUPPLIER/SHARED",
    )
    claimable_to_customer = Column(Boolean, default=False, comment="是否可向客户签证追款")

    # 成本影响
    added_material_cost = Column(Numeric(14, 2), default=0, comment="新增物料成本")
    deducted_material_cost = Column(Numeric(14, 2), default=0, comment="扣减物料成本")
    rework_hours = Column(Numeric(10, 2), default=0, comment="返工工时估算")
    rework_hourly_rate = Column(Numeric(10, 2), default=150, comment="返工时薪")
    rework_cost = Column(Numeric(14, 2), default=0, comment="返工工时成本")
    obsolete_cost = Column(Numeric(14, 2), default=0, comment="潜在呆滞料金额")
    net_cost_change = Column(Numeric(14, 2), default=0, comment="净成本变化")
    margin_impact_pct = Column(Numeric(8, 4), default=0, comment="对毛利率影响(百分点)")
    project_contract_amount = Column(Numeric(14, 2), comment="评估时合同金额快照")
    project_budget_amount = Column(Numeric(14, 2), comment="评估时预算金额快照")

    # 交期影响
    schedule_impact_days = Column(Integer, default=0, comment="交期影响天数")
    critical_path_affected = Column(Boolean, default=False, comment="是否影响关键路径")
    affected_milestones = Column(JSON, comment="受影响里程碑明细")
    milestones_synced = Column(Boolean, default=False, comment="是否已同步更新里程碑")
    milestone_sync_detail = Column(JSON, comment="里程碑同步留痕")

    # 呆滞料
    obsolete_items = Column(JSON, comment="呆滞料风险清单(含处置建议)")
    obsolete_item_count = Column(Integer, default=0, comment="呆滞料条目数")

    # 审批升级
    requires_escalation = Column(Boolean, default=False, comment="是否需要升级审批")
    escalation_reasons = Column(JSON, comment="升级原因列表")
    cost_threshold = Column(Numeric(14, 2), comment="本次使用的成本阈值")
    schedule_threshold_days = Column(Integer, comment="本次使用的交期阈值(天)")

    # 汇总
    cost_breakdown = Column(JSON, comment="成本明细结构化数据")
    impact_summary = Column(Text, comment="影响评估摘要")
    full_report = Column(JSON, comment="完整评估报告")

    status = Column(
        String(20),
        default="DRAFT",
        comment="状态: DRAFT/ASSESSED/ESCALATED/SYNCED/ARCHIVED",
    )
    assessed_by = Column(Integer, ForeignKey("users.id"), comment="评估人")
    assessed_at = Column(DateTime, comment="评估时间")
    remark = Column(Text, comment="备注")

    ecn = relationship("Ecn", foreign_keys=[ecn_id])
    project = relationship("Project", foreign_keys=[project_id])
    assessor = relationship("User", foreign_keys=[assessed_by])
    customer_visas = relationship(
        "EcnCustomerVisa",
        back_populates="assessment",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_ecn_lia_ecn", "ecn_id"),
        Index("idx_ecn_lia_project", "project_id"),
        Index("idx_ecn_lia_status", "status"),
        Index("idx_ecn_lia_escalation", "requires_escalation"),
        {"comment": "ECN成本交期呆滞料联动影响评估"},
    )


class EcnCustomerVisa(Base, TimestampMixin):
    """ECN 客户书面确认 / 签证跟踪"""

    __tablename__ = "ecn_customer_visas"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    ecn_id = Column(Integer, ForeignKey("ecn.id"), nullable=False, comment="ECN ID")
    assessment_id = Column(
        Integer,
        ForeignKey("ecn_linked_impact_assessments.id"),
        comment="关联影响评估ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")

    visa_no = Column(String(50), comment="签证编号")
    visa_amount = Column(Numeric(14, 2), default=0, comment="客户签证确认金额")
    currency = Column(String(10), default="CNY", comment="币种")
    status = Column(
        String(20),
        default=VISA_PENDING,
        comment="回签状态: PENDING/SUBMITTED/SIGNED/REJECTED/WAIVED",
    )

    customer_contact = Column(String(100), comment="客户对接人")
    submitted_at = Column(DateTime, comment="提交客户时间")
    signed_at = Column(DateTime, comment="客户回签时间")
    signed_date = Column(Date, comment="签证日期")
    rejection_reason = Column(Text, comment="拒签原因")

    written_confirmation_ref = Column(String(200), comment="书面确认附件/凭证号")
    confirmation_note = Column(Text, comment="确认说明")

    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")

    ecn = relationship("Ecn", foreign_keys=[ecn_id])
    assessment = relationship(
        "EcnLinkedImpactAssessment",
        back_populates="customer_visas",
        foreign_keys=[assessment_id],
    )
    project = relationship("Project", foreign_keys=[project_id])
    creator = relationship("User", foreign_keys=[created_by])

    __table_args__ = (
        Index("idx_ecn_visa_ecn", "ecn_id"),
        Index("idx_ecn_visa_assessment", "assessment_id"),
        Index("idx_ecn_visa_status", "status"),
        {"comment": "ECN客户签证/书面确认跟踪"},
    )
