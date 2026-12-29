# -*- coding: utf-8 -*-
"""设计评审门禁：机/电/软三方会签，作为 BOM 基线冻结前置条件。"""

from sqlalchemy import (
    Column,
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


DISCIPLINES = ("MECHANICAL", "ELECTRICAL", "SOFTWARE")
CONCLUSION_PASS = "PASS"
CONCLUSION_CONDITIONAL = "CONDITIONAL"
CONCLUSION_REJECT = "REJECT"
CONCLUSION_PENDING = "PENDING"
ALLOW_FREEZE_CONCLUSIONS = {CONCLUSION_PASS, CONCLUSION_CONDITIONAL}


class DesignReviewGate(Base, TimestampMixin):
    """设计评审门禁单（按项目/设备）。"""

    __tablename__ = "design_review_gates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    review_no = Column(String(40), nullable=False, comment="评审单号")
    title = Column(String(200), nullable=False, comment="标题")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="设备ID")
    bom_id = Column(Integer, ForeignKey("bom_headers.id"), comment="关联草稿BOM")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING/PASSED/CONDITIONAL/REJECTED/CANCELLED",
    )
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    submitted_at = Column(DateTime, comment="提交会签时间")
    completed_at = Column(DateTime, comment="会签完成时间")

    signoffs = relationship(
        "DesignReviewSignoff",
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="DesignReviewSignoff.discipline",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "review_no", name="uq_drg_tenant_review_no"),
        Index("ix_drg_tenant_project", "tenant_id", "project_id"),
        Index("ix_drg_tenant_status", "tenant_id", "status"),
        {"comment": "设计评审门禁单"},
    )


class DesignReviewSignoff(Base, TimestampMixin):
    """机/电/软三方会签记录。"""

    __tablename__ = "design_review_signoffs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    review_id = Column(
        Integer, ForeignKey("design_review_gates.id"), nullable=False, comment="评审单ID"
    )
    discipline = Column(
        String(20), nullable=False, comment="MECHANICAL/ELECTRICAL/SOFTWARE"
    )
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="责任人")
    conclusion = Column(
        String(20),
        nullable=False,
        default=CONCLUSION_PENDING,
        comment="PASS/CONDITIONAL/REJECT/PENDING",
    )
    comments = Column(Text, comment="整改意见")
    signed_by = Column(Integer, ForeignKey("users.id"), comment="实际签署人")
    signed_at = Column(DateTime, comment="签署时间")

    review = relationship("DesignReviewGate", back_populates="signoffs")

    __table_args__ = (
        UniqueConstraint("review_id", "discipline", name="uq_drg_signoff_discipline"),
        Index("ix_drg_signoff_assignee", "tenant_id", "assignee_id", "conclusion"),
        {"comment": "设计评审三方会签"},
    )
