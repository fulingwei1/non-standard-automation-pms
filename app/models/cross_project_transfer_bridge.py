# -*- coding: utf-8 -*-
"""跨项目借料/调拨与余料退库联动账本（独立模块，不改库存/ECN/齐套等并行分支）。"""

from sqlalchemy import (
    Boolean,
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


class ProjectMaterialHolding(Base, TimestampMixin):
    """项目侧已领/预留物料余额（联动模块自有账本）。"""

    __tablename__ = "cpt_project_material_holdings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_id",
            "material_id",
            "batch_number",
            "location",
            name="uq_cpt_holding_key",
        ),
        Index("idx_cpt_holding_project", "tenant_id", "project_id"),
        Index("idx_cpt_holding_material", "tenant_id", "material_id"),
        {"comment": "跨项目调拨桥接-项目物料持有余额"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    batch_number = Column(String(100), nullable=False, default="", comment="批次号")
    location = Column(String(100), nullable=False, default="", comment="项目仓位")
    issued_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="已领数量")
    reserved_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="预留数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="领用单价")
    isolation_flag = Column(
        String(20),
        nullable=False,
        default="NORMAL",
        comment="NORMAL/DEFECTIVE/STAGNANT",
    )


class CrossProjectTransferOrder(Base, TimestampMixin):
    """跨项目借料/调拨单。"""

    __tablename__ = "cpt_transfer_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "transfer_no", name="uq_cpt_transfer_no"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_cpt_transfer_idem"),
        Index("idx_cpt_transfer_status", "tenant_id", "status"),
        Index("idx_cpt_transfer_from", "tenant_id", "from_project_id"),
        Index("idx_cpt_transfer_to", "tenant_id", "to_project_id"),
        {"comment": "跨项目调拨桥接-调拨单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    transfer_no = Column(String(50), nullable=False, comment="调拨单号")
    idempotency_key = Column(String(64), nullable=False, comment="幂等键")
    from_project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="源项目ID"
    )
    to_project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="目标项目ID"
    )
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    batch_number = Column(String(100), nullable=False, default="", comment="批次号")
    from_location = Column(String(100), nullable=False, comment="源仓位")
    to_location = Column(String(100), nullable=False, comment="目标仓位")
    quantity = Column(Numeric(14, 4), nullable=False, comment="调拨数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="单价")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    transfer_reason = Column(Text, nullable=False, comment="调拨原因")
    require_return = Column(Boolean, nullable=False, default=False, comment="是否需还料")
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING/APPROVED/REJECTED/EXECUTED/CANCELLED",
    )
    impact_level = Column(String(20), nullable=True, comment="NONE/WARN/BLOCK")
    impact_message = Column(Text, nullable=True, comment="缺料风险提示")
    approver_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    approval_note = Column(Text, nullable=True, comment="审批意见")
    executed_at = Column(DateTime, nullable=True, comment="执行时间")
    executed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="执行人")
    source_cost_id = Column(
        Integer, ForeignKey("project_costs.id"), nullable=True, comment="源项目冲回成本ID"
    )
    target_cost_id = Column(
        Integer, ForeignKey("project_costs.id"), nullable=True, comment="目标项目补计成本ID"
    )
    out_tx_id = Column(Integer, nullable=True, comment="出库流水ID")
    in_tx_id = Column(Integer, nullable=True, comment="入库流水ID")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    remark = Column(Text, nullable=True, comment="备注")

    from_project = relationship("Project", foreign_keys=[from_project_id])
    to_project = relationship("Project", foreign_keys=[to_project_id])
    material = relationship("Material", foreign_keys=[material_id])


class CrossProjectReturnOrder(Base, TimestampMixin):
    """项目余料/坏料退库单。"""

    __tablename__ = "cpt_return_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "return_no", name="uq_cpt_return_no"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_cpt_return_idem"),
        Index("idx_cpt_return_project", "tenant_id", "project_id"),
        Index("idx_cpt_return_status", "tenant_id", "status"),
        {"comment": "跨项目调拨桥接-余料退库单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    return_no = Column(String(50), nullable=False, comment="退库单号")
    idempotency_key = Column(String(64), nullable=False, comment="幂等键")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    batch_number = Column(String(100), nullable=False, default="", comment="批次号")
    from_location = Column(String(100), nullable=False, comment="项目仓位")
    to_location = Column(String(100), nullable=False, comment="退回仓位")
    quantity = Column(Numeric(14, 4), nullable=False, comment="退库数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="原领用单价")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="冲回金额")
    return_type = Column(
        String(20),
        nullable=False,
        default="GOOD",
        comment="GOOD/DEFECTIVE/STAGNANT",
    )
    status = Column(
        String(20),
        nullable=False,
        default="EXECUTED",
        comment="DRAFT/EXECUTED/CANCELLED",
    )
    cost_id = Column(
        Integer, ForeignKey("project_costs.id"), nullable=True, comment="成本冲回ID"
    )
    tx_id = Column(Integer, nullable=True, comment="退库流水ID")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    remark = Column(Text, nullable=True, comment="备注")

    project = relationship("Project", foreign_keys=[project_id])
    material = relationship("Material", foreign_keys=[material_id])


class CrossProjectTransferAudit(Base, TimestampMixin):
    """调拨/退库审计日志。"""

    __tablename__ = "cpt_transfer_audits"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "action",
            "ref_type",
            "ref_id",
            "request_id",
            name="uq_cpt_audit_idem",
        ),
        Index("idx_cpt_audit_ref", "tenant_id", "ref_type", "ref_id"),
        {"comment": "跨项目调拨桥接-审计日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    action = Column(String(40), nullable=False, comment="动作")
    ref_type = Column(String(40), nullable=False, comment="TRANSFER/RETURN")
    ref_id = Column(Integer, nullable=False, comment="关联单据ID")
    request_id = Column(String(64), nullable=False, comment="请求幂等ID")
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    detail = Column(Text, nullable=True, comment="详情JSON")
