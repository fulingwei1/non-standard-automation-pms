# -*- coding: utf-8 -*-
"""ECN 客户追加费用单（Variation Order / VO）模型。"""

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

from app.models.base import Base, TimestampMixin

# 责任归属（F05）
RESP_CUSTOMER_REQUEST = "CUSTOMER_REQUEST"
RESP_DESIGN_ERROR = "DESIGN_ERROR"
RESP_SUPPLIER_CHANGE = "SUPPLIER_CHANGE"
RESP_SITE_CONDITION = "SITE_CONDITION"

CUSTOMER_SIDE_RESPONSIBILITIES = (
    RESP_CUSTOMER_REQUEST,
    "CUSTOMER",  # 兼容旧值
)

# VO 状态机
VO_DRAFT = "DRAFT"
VO_INTERNAL_REVIEW = "INTERNAL_REVIEW"
VO_PENDING_CUSTOMER = "PENDING_CUSTOMER"
VO_CUSTOMER_SIGNED = "CUSTOMER_SIGNED"
VO_CUSTOMER_REJECTED_ABSORBED = "CUSTOMER_REJECTED_ABSORBED"

VO_TRANSITIONS = {
    VO_DRAFT: {VO_INTERNAL_REVIEW},
    VO_INTERNAL_REVIEW: {VO_PENDING_CUSTOMER, VO_DRAFT},
    VO_PENDING_CUSTOMER: {VO_CUSTOMER_SIGNED, VO_CUSTOMER_REJECTED_ABSORBED},
    VO_CUSTOMER_SIGNED: set(),
    VO_CUSTOMER_REJECTED_ABSORBED: set(),
}


class EcnVariationOrder(Base, TimestampMixin):
    """客户变更追加费用单（Variation Order）。"""

    __tablename__ = "ecn_variation_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    # 窝工超期追费 VO 可无 ECN，source_type=FIELD_STANDBY_OVERAGE
    ecn_id = Column(Integer, ForeignKey("ecn.id"), nullable=True, comment="ECN ID（窝工追费可空）")
    assessment_id = Column(
        Integer,
        ForeignKey("ecn_linked_impact_assessments.id"),
        comment="关联影响评估ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    contract_id = Column(Integer, ForeignKey("contracts.id"), comment="合同ID")
    source_type = Column(
        String(40),
        default="ECN",
        comment="来源: ECN / FIELD_STANDBY_OVERAGE",
    )
    source_ref_id = Column(Integer, comment="来源业务ID（如窝工汇总批次）")
    overage_man_days = Column(
        Numeric(10, 2), comment="本张 VO 已主张的超期驻场人天（窝工追费用）"
    )

    vo_no = Column(String(50), nullable=False, comment="VO编号")
    status = Column(String(40), default=VO_DRAFT, comment="VO状态")
    responsibility = Column(
        String(40),
        comment="责任归属: CUSTOMER_REQUEST/DESIGN_ERROR/SUPPLIER_CHANGE/SITE_CONDITION",
    )

    material_delta_amount = Column(Numeric(14, 2), default=0, comment="材料增量")
    labor_delta_amount = Column(Numeric(14, 2), default=0, comment="工时增量")
    obsolete_loss_amount = Column(Numeric(14, 2), default=0, comment="呆滞料损失")
    suggested_vo_amount = Column(Numeric(14, 2), default=0, comment="建议追加报价")

    schedule_delay_days = Column(Integer, default=0, comment="交期顺延天数")
    critical_path_days = Column(Integer, default=0, comment="关键路径影响天数")
    estimated_new_delivery_date = Column(Date, comment="预计新交付日")
    contract_delay_warning = Column(Boolean, default=False, comment="是否触发合同延期预警")

    customer_contact = Column(String(100), comment="客户对接人")
    customer_signed_at = Column(DateTime, comment="客户签字确认时间")
    rejection_reason = Column(Text, comment="客户拒付原因")

    contract_amendment_id = Column(
        Integer, ForeignKey("contract_amendments.id"), comment="合同增补记录ID"
    )
    contract_amount_before = Column(Numeric(14, 2), comment="回写前合同金额")
    contract_amount_after = Column(Numeric(14, 2), comment="回写后合同金额")
    margin_baseline_before = Column(Numeric(8, 4), comment="回写前毛利基线(百分点)")
    margin_baseline_after = Column(Numeric(8, 4), comment="回写后毛利基线(百分点)")

    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")

    ecn = relationship("Ecn", foreign_keys=[ecn_id])
    assessment = relationship("EcnLinkedImpactAssessment", foreign_keys=[assessment_id])
    project = relationship("Project", foreign_keys=[project_id])
    audit_logs = relationship(
        "EcnVoAuditLog",
        back_populates="variation_order",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="EcnVoAuditLog.id",
    )

    __table_args__ = (
        Index("idx_ecn_vo_ecn", "ecn_id"),
        Index("idx_ecn_vo_project", "project_id"),
        Index("idx_ecn_vo_status", "status"),
        Index("uq_ecn_vo_no", "vo_no", unique=True),
        {"comment": "ECN客户追加费用单(VO)"},
    )


class EcnVoAuditLog(Base):
    """VO 不可篡改审计轨迹（仅追加）。"""

    __tablename__ = "ecn_vo_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    vo_id = Column(
        Integer, ForeignKey("ecn_variation_orders.id"), nullable=False, comment="VO ID"
    )
    action = Column(String(40), nullable=False, comment="动作")
    from_status = Column(String(40), comment="原状态")
    to_status = Column(String(40), comment="新状态")
    actor_id = Column(Integer, ForeignKey("users.id"), comment="操作人")
    detail = Column(Text, comment="明细JSON/文本")
    created_at = Column(DateTime, nullable=False, comment="记录时间")

    variation_order = relationship(
        "EcnVariationOrder", back_populates="audit_logs", foreign_keys=[vo_id]
    )

    __table_args__ = (
        Index("idx_ecn_vo_audit_vo", "vo_id"),
        {"comment": "ECN VO审计轨迹"},
    )
