# -*- coding: utf-8 -*-
"""外协机加进度 / IQC 质检处置 / 供应商绩效快照模型。

挂接既有 outsourcing_orders / vendors / projects，不另起平行主数据。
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


class OutsourcingMachiningTrack(Base, TimestampMixin):
    """外协机加件工序进度追踪头。"""

    __tablename__ = "outsourcing_machining_tracks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "order_id", name="uq_os_machining_track_order"),
        Index("idx_os_machining_track_tenant", "tenant_id", "alert_level"),
        Index("idx_os_machining_track_vendor", "vendor_id"),
        Index("idx_os_machining_track_stage", "current_stage"),
        {"comment": "外协机加工序进度追踪"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    track_no = Column(String(50), nullable=False, unique=True, comment="追踪单号")
    order_id = Column(
        Integer, ForeignKey("outsourcing_orders.id"), nullable=False, comment="外协订单ID"
    )
    order_item_id = Column(
        Integer, ForeignKey("outsourcing_order_items.id"), nullable=True, comment="明细ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    part_name = Column(String(200), comment="零件名称")
    drawing_no = Column(String(100), comment="图号")
    drawing_version = Column(String(40), comment="图纸版本号")
    quantity = Column(Numeric(14, 4), default=0, comment="数量")
    current_stage = Column(
        String(40),
        nullable=False,
        default="MATERIAL_PREP",
        comment="当前工序节点",
    )
    promised_date = Column(Date, nullable=False, comment="外协承诺交期")
    alert_level = Column(
        String(10), nullable=False, default="NONE", comment="预警: NONE/YELLOW/RED"
    )
    delay_reason = Column(Text, comment="延期原因")
    status = Column(String(20), nullable=False, default="ACTIVE", comment="ACTIVE/CLOSED")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    stage_logs = relationship(
        "OutsourcingMachiningStageLog",
        back_populates="track",
        cascade="all, delete-orphan",
        order_by="OutsourcingMachiningStageLog.id",
    )


class OutsourcingMachiningStageLog(Base, TimestampMixin):
    """机加工序节点完成日志。"""

    __tablename__ = "outsourcing_machining_stage_logs"
    __table_args__ = (
        UniqueConstraint("track_id", "stage_code", name="uq_os_machining_stage"),
        Index("idx_os_machining_stage_track", "track_id"),
        Index("idx_os_machining_stage_tenant", "tenant_id"),
        {"comment": "外协机加工序节点日志"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    track_id = Column(
        Integer,
        ForeignKey("outsourcing_machining_tracks.id"),
        nullable=False,
        comment="追踪头ID",
    )
    stage_code = Column(String(40), nullable=False, comment="工序代码")
    stage_seq = Column(Integer, nullable=False, comment="工序序号")
    promised_at = Column(Date, comment="该节点承诺完成日")
    completed_at = Column(DateTime, comment="实际完成时间")
    delay_reason = Column(Text, comment="延期原因")
    remark = Column(Text, comment="备注")
    reported_by = Column(Integer, ForeignKey("users.id"), comment="报告人")

    track = relationship("OutsourcingMachiningTrack", back_populates="stage_logs")


class OutsourcingIqcInspection(Base, TimestampMixin):
    """外协来料检验单（IQC）。"""

    __tablename__ = "outsourcing_iqc_inspections"
    __table_args__ = (
        UniqueConstraint("tenant_id", "inspection_no", name="uq_os_iqc_no"),
        Index("idx_os_iqc_tenant_result", "tenant_id", "inspect_result"),
        Index("idx_os_iqc_order", "order_id"),
        Index("idx_os_iqc_vendor", "vendor_id"),
        Index("idx_os_iqc_project", "project_id"),
        {"comment": "外协来料检验单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    inspection_no = Column(String(50), nullable=False, comment="检验单号")
    order_id = Column(
        Integer, ForeignKey("outsourcing_orders.id"), nullable=False, comment="外协订单ID"
    )
    delivery_id = Column(
        Integer, ForeignKey("outsourcing_deliveries.id"), nullable=True, comment="送货单ID"
    )
    track_id = Column(
        Integer,
        ForeignKey("outsourcing_machining_tracks.id"),
        nullable=True,
        comment="机加追踪ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    drawing_no = Column(String(100), comment="图号")
    drawing_version = Column(String(40), comment="图纸版本号")
    inspect_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="检验数量")
    qualified_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="合格数")
    rejected_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="不合格数")
    defect_category = Column(
        String(40),
        comment="不良分类: DIMENSION/SURFACE/MATERIAL/MISSING_PROCESS/APPEARANCE",
    )
    defect_description = Column(Text, comment="不良描述")
    inspect_result = Column(
        String(20), nullable=False, default="PENDING", comment="PASS/FAIL/PARTIAL/PENDING"
    )
    is_first_pass = Column(Boolean, nullable=False, default=True, comment="是否一次送检")
    inspector_id = Column(Integer, ForeignKey("users.id"), comment="检验员")
    inspected_at = Column(DateTime, comment="检验时间")
    status = Column(String(20), nullable=False, default="DRAFT", comment="DRAFT/CONFIRMED/CLOSED")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    disposition = relationship(
        "OutsourcingIqcDisposition",
        back_populates="inspection",
        uselist=False,
        cascade="all, delete-orphan",
    )


class OutsourcingIqcDisposition(Base, TimestampMixin):
    """IQC 不合格处置与成本归责。"""

    __tablename__ = "outsourcing_iqc_dispositions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "disposition_no", name="uq_os_iqc_disp_no"),
        UniqueConstraint("inspection_id", name="uq_os_iqc_disp_inspection"),
        Index("idx_os_iqc_disp_type", "tenant_id", "disposition_type"),
        Index("idx_os_iqc_disp_party", "cost_party"),
        {"comment": "外协IQC不合格处置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    disposition_no = Column(String(50), nullable=False, comment="处置单号")
    inspection_id = Column(
        Integer,
        ForeignKey("outsourcing_iqc_inspections.id"),
        nullable=False,
        comment="检验单ID",
    )
    disposition_type = Column(
        String(30),
        nullable=False,
        comment="CONCESSION/SUPPLIER_REWORK/RETURN_AND_REPLACE",
    )
    # 让步接收
    deviation_note = Column(Text, comment="偏离说明(让步必填)")
    engineering_approver_id = Column(Integer, ForeignKey("users.id"), comment="工程审批人")
    engineering_approved_at = Column(DateTime, comment="工程审批时间")
    engineering_sign = Column(String(120), comment="工程审批签字留痕")
    # 供应商返工
    rework_requirement = Column(Text, comment="返工要求")
    rework_due_date = Column(Date, comment="预计返工交期")
    rework_cost = Column(Numeric(14, 2), default=0, comment="返工费用")
    # 退货急补
    urgent_order_no = Column(String(50), comment="加急补件单号")
    urgent_priority = Column(String(20), default="NORMAL", comment="优先级 HIGH/NORMAL")
    # 成本归责
    cost_amount = Column(Numeric(14, 2), default=0, comment="不良费用金额")
    cost_party = Column(
        String(30),
        comment="责任方: SUPPLIER/INTERNAL_DESIGN/SHARED",
    )
    supplier_share_amount = Column(Numeric(14, 2), default=0, comment="外协承担金额")
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/EXECUTED/CLOSED",
    )
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    inspection = relationship("OutsourcingIqcInspection", back_populates="disposition")


class OutsourcingVendorPerfScore(Base, TimestampMixin):
    """外协供应商期间绩效快照（OTD/FPY/质量损失/评级）。"""

    __tablename__ = "outsourcing_vendor_perf_scores"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "vendor_id",
            "period_type",
            "period_key",
            name="uq_os_vendor_perf_period",
        ),
        Index("idx_os_vendor_perf_grade", "tenant_id", "grade"),
        Index("idx_os_vendor_perf_vendor", "vendor_id"),
        {"comment": "外协供应商绩效快照"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=False, comment="外协商ID")
    period_type = Column(String(10), nullable=False, default="MONTH", comment="MONTH/QUARTER/YEAR")
    period_key = Column(String(20), nullable=False, comment="期间键")
    period_start = Column(Date, nullable=False, comment="期间开始")
    period_end = Column(Date, nullable=False, comment="期间结束")

    total_batches = Column(Integer, nullable=False, default=0, comment="总交付批次")
    on_time_batches = Column(Integer, nullable=False, default=0, comment="按期交付批次")
    otd_rate = Column(Numeric(7, 4), nullable=False, default=0, comment="准交率%")

    total_inspections = Column(Integer, nullable=False, default=0, comment="总送检数")
    first_pass_count = Column(Integer, nullable=False, default=0, comment="一次检验合格数")
    fpy_rate = Column(Numeric(7, 4), nullable=False, default=0, comment="一次合格率%")

    quality_loss_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="累计返工/质量损失额"
    )
    overall_score = Column(Numeric(7, 2), nullable=False, default=0, comment="综合绩效分")
    grade = Column(String(1), nullable=False, default="D", comment="A/B/C/D")
    rank_no = Column(Integer, comment="排名")
    elimination_warn = Column(
        Boolean, nullable=False, default=False, comment="D级淘汰预警"
    )
    calculated_at = Column(DateTime, comment="计算时间")
    calculated_by = Column(Integer, ForeignKey("users.id"), comment="计算人")
