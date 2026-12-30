# -*- coding: utf-8 -*-
"""车间装配/厂内联调进度 + 装箱发运签收闭环模型。"""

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


class AssemblyCommissioningTask(Base, TimestampMixin):
    """装配联调任务（按机台/工位追踪 5 阶段进度）。"""

    __tablename__ = "assembly_commissioning_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_no = Column(String(50), nullable=False, comment="装配联调任务编号")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="机台ID")
    workshop_id = Column(Integer, ForeignKey("workshop.id"), comment="车间ID")
    station_name = Column(String(100), comment="工位名称")
    stage = Column(
        String(40),
        nullable=False,
        default="KIT_READY",
        comment="阶段：KIT_READY/MECHANICAL_ASSEMBLY/ELECTRICAL_WIRING/IN_HOUSE_COMMISSIONING/FAT_READY",
    )
    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="状态：ACTIVE/BLOCKED/COMPLETED/CANCELLED",
    )
    progress_pct = Column(Integer, nullable=False, default=0, comment="进度百分比 0-100")
    owner_user_id = Column(Integer, ForeignKey("users.id"), comment="装配负责人用户ID")
    owner_name = Column(String(100), comment="装配负责人姓名")
    planned_start = Column(Date, comment="计划开始日")
    planned_end = Column(Date, comment="计划结束日")
    actual_start = Column(Date, comment="实际开始日")
    actual_end = Column(Date, comment="实际结束日")
    predicted_fat_ready_date = Column(Date, comment="预计FAT就绪日")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    blockers = relationship(
        "AssemblyBlocker",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "task_no", name="uq_asm_task_no_tenant"),
        Index("idx_asm_task_project", "tenant_id", "project_id"),
        Index("idx_asm_task_machine", "tenant_id", "machine_id"),
        Index("idx_asm_task_stage", "tenant_id", "stage"),
        Index("idx_asm_task_status", "tenant_id", "status"),
        Index("idx_asm_task_workshop", "tenant_id", "workshop_id"),
        {"comment": "装配联调任务"},
    )


class AssemblyBlocker(Base, TimestampMixin):
    """装配联调异常阻塞（缺料/设计问题/外协返工）。"""

    __tablename__ = "assembly_blockers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_id = Column(
        Integer,
        ForeignKey("assembly_commissioning_tasks.id", ondelete="CASCADE"),
        nullable=False,
        comment="装配联调任务ID",
    )
    blocker_type = Column(
        String(40),
        nullable=False,
        comment="阻塞类型：MATERIAL_SHORTAGE/DESIGN_ISSUE/OUTSOURCING_REWORK",
    )
    title = Column(String(200), nullable=False, comment="阻塞标题")
    description = Column(Text, comment="阻塞描述")
    station_name = Column(String(100), comment="卡点工位")
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="状态：OPEN/RESOLVED/CANCELLED",
    )
    linked_issue_id = Column(Integer, comment="关联问题/排查单ID")
    linked_ref = Column(String(100), comment="关联外部单号")
    reported_by = Column(Integer, ForeignKey("users.id"), comment="上报人")
    reported_at = Column(DateTime, comment="上报时间")
    resolved_by = Column(Integer, ForeignKey("users.id"), comment="解除人")
    resolved_at = Column(DateTime, comment="解除时间")
    resolution_note = Column(Text, comment="解除说明")

    task = relationship("AssemblyCommissioningTask", back_populates="blockers")

    __table_args__ = (
        Index("idx_asm_blocker_task", "task_id"),
        Index("idx_asm_blocker_status", "tenant_id", "status"),
        Index("idx_asm_blocker_type", "tenant_id", "blocker_type"),
        {"comment": "装配联调阻塞记录"},
    )


class ShipmentOrder(Base, TimestampMixin):
    """装箱发运单（含双门禁与客户签收闭环）。"""

    __tablename__ = "shipment_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    shipment_no = Column(String(50), nullable=False, comment="发运单号")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="机台ID")
    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/GATE_PASSED/PACKED/SHIPPED/ARRIVED/CUSTOMER_SIGNED",
    )
    # 技术门禁
    tech_gate_passed = Column(Boolean, nullable=False, default=False, comment="技术门禁是否通过")
    tech_gate_message = Column(String(500), comment="技术门禁说明")
    tech_override_active = Column(Boolean, nullable=False, default=False, comment="技术特批是否生效")
    # 财务门禁
    finance_gate_passed = Column(
        Boolean, nullable=False, default=False, comment="财务门禁是否通过"
    )
    finance_gate_message = Column(String(500), comment="财务门禁说明")
    finance_arrears_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="发货前欠款金额"
    )
    finance_override_active = Column(
        Boolean, nullable=False, default=False, comment="财务特批是否生效"
    )
    finance_override_reason = Column(Text, comment="财务特批原因")
    finance_override_by = Column(Integer, ForeignKey("users.id"), comment="财务特批审批人")
    finance_override_at = Column(DateTime, comment="财务特批时间")
    # 物流
    carrier_name = Column(String(100), comment="承运商")
    tracking_no = Column(String(100), comment="运单号")
    ship_date = Column(Date, comment="发运日期")
    eta_date = Column(Date, comment="预计到达日")
    arrived_at = Column(DateTime, comment="到达时间")
    # 客户签收
    signed_by_name = Column(String(100), comment="客户签收人")
    signed_at = Column(DateTime, comment="签收日期时间")
    damage_note = Column(Text, comment="破损/缺件备注")
    field_ready = Column(
        Boolean, nullable=False, default=False, comment="可转入现场调试就绪信号"
    )
    field_task_id = Column(Integer, comment="自动创建的现场调试任务ID")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    packing_items = relationship(
        "ShipmentPackingItem",
        back_populates="shipment",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "shipment_no", name="uq_shipment_no_tenant"),
        Index("idx_shipment_project", "tenant_id", "project_id"),
        Index("idx_shipment_machine", "tenant_id", "machine_id"),
        Index("idx_shipment_status", "tenant_id", "status"),
        Index("idx_shipment_field_ready", "tenant_id", "field_ready"),
        {"comment": "装箱发运单"},
    )


class ShipmentPackingItem(Base, TimestampMixin):
    """发运装箱明细。"""

    __tablename__ = "shipment_packing_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    shipment_id = Column(
        Integer,
        ForeignKey("shipment_orders.id", ondelete="CASCADE"),
        nullable=False,
        comment="发运单ID",
    )
    category = Column(
        String(40),
        nullable=False,
        comment="分类：MAIN_EQUIPMENT/PARTS_BOX/SPARE_PARTS/SPECIAL_FIXTURE/TECH_DOCS",
    )
    item_name = Column(String(200), nullable=False, comment="品名")
    box_no = Column(String(50), comment="箱号")
    quantity = Column(Numeric(12, 2), nullable=False, default=1, comment="数量")
    unit = Column(String(20), default="PCS", comment="单位")
    gross_weight_kg = Column(Numeric(12, 3), comment="毛重kg")
    net_weight_kg = Column(Numeric(12, 3), comment="净重kg")
    length_cm = Column(Numeric(10, 2), comment="长cm")
    width_cm = Column(Numeric(10, 2), comment="宽cm")
    height_cm = Column(Numeric(10, 2), comment="高cm")
    checked_by_name = Column(String(100), comment="清点人")
    checked_at = Column(DateTime, comment="清点时间")
    remark = Column(Text, comment="备注")
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")

    shipment = relationship("ShipmentOrder", back_populates="packing_items")

    __table_args__ = (
        Index("idx_packing_shipment", "shipment_id"),
        Index("idx_packing_category", "tenant_id", "category"),
        {"comment": "发运装箱明细"},
    )
