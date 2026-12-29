# -*- coding: utf-8 -*-
"""研发样机与报废处置台账模型（IPO 内控：ZG-030/ZG-031）。"""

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


class RdPrototype(Base, TimestampMixin):
    """研发样机台账"""

    __tablename__ = "rd_prototypes"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    prototype_no = Column(String(50), nullable=False, comment="样机编号")
    name = Column(String(200), nullable=False, comment="样机名称")
    spec_model = Column(String(200), comment="规格型号")
    source = Column(
        String(20),
        nullable=False,
        default="SELF_MADE",
        comment="来源：SELF_MADE/PURCHASED/MODIFIED",
    )
    rd_project_id = Column(
        Integer, ForeignKey("rd_project.id"), nullable=True, comment="关联研发项目ID"
    )
    material_cost = Column(
        Numeric(14, 2), default=0, nullable=False, comment="研发物料领用归集成本"
    )
    status = Column(
        String(20),
        nullable=False,
        default="DEVELOPING",
        comment="状态：DEVELOPING/TESTING/CAPITALIZED/SOLD/DISASSEMBLED/SCRAPPED",
    )
    custodian_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="保管人ID")
    custodian_name = Column(String(50), comment="保管人姓名")
    storage_location = Column(String(200), comment="存放位置")
    inbound_date = Column(Date, nullable=True, comment="入库日期")
    remark = Column(Text, comment="备注")
    is_active = Column(Boolean, default=True, nullable=False, comment="是否有效")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人ID")

    rd_project = relationship("RdProject")
    custodian = relationship("User", foreign_keys=[custodian_id])
    status_logs = relationship(
        "RdPrototypeStatusLog",
        back_populates="prototype",
        cascade="all, delete-orphan",
        order_by="RdPrototypeStatusLog.id",
    )
    movements = relationship(
        "RdPrototypeMovement",
        back_populates="prototype",
        cascade="all, delete-orphan",
        order_by="RdPrototypeMovement.id",
    )

    __table_args__ = (
        Index("uq_rd_prototypes_tenant_no", "tenant_id", "prototype_no", unique=True),
        Index("idx_rd_prototypes_project", "rd_project_id"),
        Index("idx_rd_prototypes_status", "status"),
        Index("idx_rd_prototypes_tenant", "tenant_id"),
        {"comment": "研发样机台账"},
    )


class RdPrototypeStatusLog(Base, TimestampMixin):
    """样机状态流转审计日志"""

    __tablename__ = "rd_prototype_status_logs"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    prototype_id = Column(
        Integer, ForeignKey("rd_prototypes.id"), nullable=False, comment="样机ID"
    )
    from_status = Column(String(20), nullable=True, comment="原状态")
    to_status = Column(String(20), nullable=False, comment="新状态")
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="变更人ID")
    changed_at = Column(DateTime, nullable=False, comment="变更时间")
    approval_ref = Column(String(100), comment="审批/依据编号")
    basis_note = Column(Text, comment="审批/依据说明")

    prototype = relationship("RdPrototype", back_populates="status_logs")
    changer = relationship("User", foreign_keys=[changed_by])

    __table_args__ = (
        Index("idx_rd_proto_status_log_proto", "prototype_id"),
        Index("idx_rd_proto_status_log_tenant", "tenant_id"),
        {"comment": "研发样机状态流转审计日志"},
    )


class RdPrototypeMovement(Base, TimestampMixin):
    """样机入库与去向变更记录"""

    __tablename__ = "rd_prototype_movements"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    prototype_id = Column(
        Integer, ForeignKey("rd_prototypes.id"), nullable=False, comment="样机ID"
    )
    movement_type = Column(
        String(30),
        nullable=False,
        comment="变更类型：INBOUND/LOCATION_CHANGE/CUSTODIAN_CHANGE/DISPOSITION",
    )
    from_location = Column(String(200), comment="原存放位置")
    to_location = Column(String(200), comment="新存放位置")
    from_custodian = Column(String(50), comment="原保管人")
    to_custodian = Column(String(50), comment="新保管人")
    note = Column(Text, comment="说明")
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="登记人ID")
    recorded_at = Column(DateTime, nullable=False, comment="登记时间")

    prototype = relationship("RdPrototype", back_populates="movements")
    recorder = relationship("User", foreign_keys=[recorded_by])

    __table_args__ = (
        Index("idx_rd_proto_movement_proto", "prototype_id"),
        Index("idx_rd_proto_movement_tenant", "tenant_id"),
        {"comment": "研发样机入库与去向变更记录"},
    )


class RdScrapDisposal(Base, TimestampMixin):
    """研发样机与废料报废处置台账"""

    __tablename__ = "rd_scrap_disposals"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    scrap_no = Column(String(50), nullable=False, comment="报废单号")
    rd_project_id = Column(
        Integer, ForeignKey("rd_project.id"), nullable=True, comment="关联研发项目ID"
    )
    prototype_id = Column(
        Integer, ForeignKey("rd_prototypes.id"), nullable=True, comment="关联样机ID"
    )
    scrap_reason = Column(Text, nullable=False, comment="报废原因")
    technical_conclusion = Column(Text, comment="技术鉴定结论")
    book_cost = Column(Numeric(14, 2), default=0, nullable=False, comment="账面成本")
    residual_value_assessed = Column(
        Numeric(14, 2), default=0, nullable=False, comment="残值评估金额"
    )
    disposal_method = Column(
        String(30),
        nullable=True,
        comment="处置方式：SALE/DISASSEMBLE_REUSE/DESTROY",
    )
    residual_received_amount = Column(
        Numeric(14, 2), default=0, nullable=False, comment="残值回款金额"
    )
    voucher_no = Column(String(100), comment="财务入账凭证号")
    attachment_refs = Column(Text, comment="附件记录")
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="状态：DRAFT/PENDING/APPROVED/DISPOSED",
    )
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="提交人ID")
    submitted_at = Column(DateTime, nullable=True, comment="提交时间")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人ID")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    approval_remark = Column(Text, comment="审批意见")
    disposed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="处置人ID")
    disposed_at = Column(DateTime, nullable=True, comment="处置时间")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人ID")

    rd_project = relationship("RdProject")
    prototype = relationship("RdPrototype")

    __table_args__ = (
        Index("uq_rd_scrap_tenant_no", "tenant_id", "scrap_no", unique=True),
        Index("idx_rd_scrap_project", "rd_project_id"),
        Index("idx_rd_scrap_prototype", "prototype_id"),
        Index("idx_rd_scrap_status", "status"),
        Index("idx_rd_scrap_tenant", "tenant_id"),
        {"comment": "研发样机与废料报废处置台账"},
    )
