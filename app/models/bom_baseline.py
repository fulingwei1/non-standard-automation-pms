# -*- coding: utf-8 -*-
"""BOM 发布基线：不可变快照、版本对比与引用校验。"""

from sqlalchemy import (
    Column,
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


class BomBaseline(Base, TimestampMixin):
    """BOM 发布基线头（冻结后不可变）。"""

    __tablename__ = "bom_baselines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    baseline_no = Column(String(40), nullable=False, comment="基线编号")
    version = Column(String(20), nullable=False, comment="版本号如 V1.0")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="设备ID")
    bom_id = Column(Integer, ForeignKey("bom_headers.id"), nullable=False, comment="来源BOM")
    design_review_id = Column(
        Integer,
        ForeignKey("design_review_gates.id"),
        nullable=False,
        comment="关联设计评审门禁单",
    )
    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE/SUPERSEDED/VOID",
    )
    bom_no = Column(String(50), nullable=False, comment="来源BOM编号快照")
    bom_name = Column(String(200), nullable=False, comment="来源BOM名称快照")
    bom_version = Column(String(20), comment="来源BOM版本快照")
    total_items = Column(Integer, nullable=False, default=0, comment="明细行数")
    total_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="总金额")
    frozen_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="冻结人")
    frozen_at = Column(DateTime, nullable=False, comment="冻结时间")
    voided_by = Column(Integer, ForeignKey("users.id"), comment="作废人")
    voided_at = Column(DateTime, comment="作废时间")
    void_reason = Column(String(500), comment="作废原因")
    remark = Column(Text, comment="备注")

    items = relationship(
        "BomBaselineItem",
        back_populates="baseline",
        cascade="all, delete-orphan",
        order_by="BomBaselineItem.item_no",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "baseline_no", name="uq_bom_bl_tenant_no"),
        UniqueConstraint(
            "tenant_id", "project_id", "machine_id", "version", name="uq_bom_bl_scope_ver"
        ),
        Index("ix_bom_bl_tenant_project", "tenant_id", "project_id"),
        Index("ix_bom_bl_tenant_status", "tenant_id", "status"),
        Index("ix_bom_bl_bom", "tenant_id", "bom_id"),
        {"comment": "BOM发布基线头"},
    )


class BomBaselineItem(Base, TimestampMixin):
    """BOM 基线物料快照明细（冻结后只读）。"""

    __tablename__ = "bom_baseline_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    baseline_id = Column(
        Integer, ForeignKey("bom_baselines.id"), nullable=False, comment="基线ID"
    )
    item_no = Column(Integer, nullable=False, comment="行号")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    specification = Column(String(500), comment="规格型号")
    brand = Column(String(100), comment="品牌")
    drawing_no = Column(String(100), comment="图号")
    unit = Column(String(20), default="件", comment="单位")
    quantity = Column(Numeric(10, 4), nullable=False, comment="数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="单价")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    source_type = Column(String(20), comment="来源类型")
    level = Column(Integer, default=1, comment="层级")
    sort_order = Column(Integer, default=0, comment="排序")
    remark = Column(Text, comment="备注")

    baseline = relationship("BomBaseline", back_populates="items")

    __table_args__ = (
        UniqueConstraint("baseline_id", "item_no", name="uq_bom_bl_item_no"),
        Index("ix_bom_bl_item_code", "baseline_id", "material_code"),
        {"comment": "BOM发布基线明细快照"},
    )
