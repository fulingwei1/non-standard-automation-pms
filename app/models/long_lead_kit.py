# -*- coding: utf-8 -*-
"""
长交期物料齐套红绿灯模型

独立于终验/ECN/研发样机模块，专责长交期关键件齐套状态、催料跟进与承诺履约追踪。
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

from .base import Base, TimestampMixin


class LongLeadKitConfig(Base, TimestampMixin):
    """租户级长交期齐套配置"""

    __tablename__ = "long_lead_kit_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    lead_time_threshold_days = Column(
        Integer, nullable=False, default=21, comment="长交期判定阈值(天)"
    )
    buffer_days = Column(
        Integer, nullable=False, default=5, comment="交期缓冲不足阈值(天)"
    )
    assembly_stage_code = Column(
        String(20), nullable=False, default="S5", comment="装配节点阶段编码"
    )
    is_active = Column(Boolean, default=True, comment="是否启用")
    remark = Column(Text, comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="更新人")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_long_lead_kit_config_tenant"),
        Index("idx_llk_config_tenant", "tenant_id"),
        {"comment": "长交期齐套红绿灯配置"},
    )


class LongLeadMaterialMark(Base, TimestampMixin):
    """物料长交期标记（覆盖或补充 lead_time_days 自动判定）"""

    __tablename__ = "long_lead_material_marks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    material_id = Column(
        Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID"
    )
    is_long_lead = Column(Boolean, nullable=False, default=True, comment="是否长交期")
    is_critical = Column(Boolean, nullable=False, default=True, comment="是否关键件")
    lead_time_days_override = Column(Integer, comment="交期天数覆盖值")
    remark = Column(Text, comment="备注")
    marked_by = Column(Integer, ForeignKey("users.id"), comment="标记人")

    material = relationship("Material", foreign_keys=[material_id])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "material_id", name="uq_long_lead_material_mark"
        ),
        Index("idx_llk_mark_material", "material_id"),
        Index("idx_llk_mark_tenant", "tenant_id"),
        {"comment": "长交期物料标记"},
    )


class LongLeadKitSnapshot(Base, TimestampMixin):
    """项目级长交期齐套红绿灯快照"""

    __tablename__ = "long_lead_kit_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    traffic_light = Column(
        String(10), nullable=False, default="GREEN", comment="红黄绿灯 RED/YELLOW/GREEN"
    )
    overall_kit_rate = Column(
        Numeric(7, 4), nullable=False, default=0, comment="整体齐套率 0-1"
    )
    long_lead_kit_rate = Column(
        Numeric(7, 4), nullable=False, default=0, comment="长交期件齐套率 0-1"
    )
    total_bom_items = Column(Integer, default=0, comment="BOM物料行数")
    long_lead_item_count = Column(Integer, default=0, comment="长交期物料行数")
    red_count = Column(Integer, default=0, comment="红灯物料数")
    yellow_count = Column(Integer, default=0, comment="黄灯物料数")
    green_count = Column(Integer, default=0, comment="绿灯物料数")
    bottleneck_count = Column(Integer, default=0, comment="卡脖子物料数")
    assembly_required_date = Column(Date, comment="装配需用日(倒推基准)")
    snapshot_date = Column(Date, nullable=False, comment="快照日期")
    calculated_at = Column(DateTime, comment="计算时间")
    remark = Column(Text, comment="备注")

    project = relationship("Project", foreign_keys=[project_id])

    __table_args__ = (
        Index("idx_llk_snap_project", "project_id"),
        Index("idx_llk_snap_light", "traffic_light"),
        Index("idx_llk_snap_tenant_date", "tenant_id", "snapshot_date"),
        {"comment": "项目长交期齐套红绿灯快照"},
    )


class LongLeadBottleneckItem(Base, TimestampMixin):
    """卡脖子长交期缺料项"""

    __tablename__ = "long_lead_bottleneck_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    snapshot_id = Column(
        Integer,
        ForeignKey("long_lead_kit_snapshots.id"),
        comment="关联快照ID",
    )
    bom_item_id = Column(Integer, ForeignKey("bom_items.id"), comment="BOM行ID")
    material_id = Column(
        Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID"
    )
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    traffic_light = Column(
        String(10), nullable=False, default="YELLOW", comment="物料级红绿灯"
    )
    required_qty = Column(Numeric(12, 4), nullable=False, default=0, comment="需求数量")
    available_qty = Column(Numeric(12, 4), nullable=False, default=0, comment="可用库存")
    in_transit_qty = Column(Numeric(12, 4), nullable=False, default=0, comment="在途数量")
    shortage_qty = Column(Numeric(12, 4), nullable=False, default=0, comment="缺口数量")
    supplier_id = Column(Integer, ForeignKey("vendors.id"), comment="供应商ID")
    supplier_name = Column(String(200), comment="供应商名称")
    eta = Column(Date, comment="预计到货日ETA")
    promised_date = Column(Date, comment="当前承诺到货日")
    required_date = Column(Date, comment="最晚需到货日")
    delay_days = Column(Integer, default=0, comment="延误天数")
    buffer_days = Column(Integer, default=0, comment="剩余缓冲天数")
    assembly_stage_code = Column(String(20), default="S5", comment="影响装配节点")
    purchase_order_id = Column(
        Integer, ForeignKey("purchase_orders.id"), comment="关联采购单"
    )
    purchase_order_no = Column(String(50), comment="采购单号")
    buyer_id = Column(Integer, ForeignKey("users.id"), comment="采购跟单人ID")
    buyer_name = Column(String(100), comment="采购跟单人姓名")
    has_purchase_order = Column(Boolean, default=False, comment="是否已下采购单")
    is_kitted = Column(Boolean, default=False, comment="是否已齐套")
    alternative_plan = Column(Text, comment="替代料方案摘要")
    status = Column(
        String(20), nullable=False, default="OPEN", comment="状态 OPEN/CLOSED"
    )

    project = relationship("Project", foreign_keys=[project_id])
    material = relationship("Material", foreign_keys=[material_id])

    __table_args__ = (
        Index("idx_llk_bn_project", "project_id"),
        Index("idx_llk_bn_light", "traffic_light"),
        Index("idx_llk_bn_buyer", "buyer_id"),
        Index("idx_llk_bn_delay", "delay_days"),
        Index("idx_llk_bn_tenant_status", "tenant_id", "status"),
        {"comment": "长交期卡脖子缺料清单"},
    )


class LongLeadExpediteLog(Base, TimestampMixin):
    """催料跟进日志"""

    __tablename__ = "long_lead_expedite_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    bottleneck_item_id = Column(
        Integer,
        ForeignKey("long_lead_bottleneck_items.id"),
        nullable=False,
        comment="缺料项ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    action_type = Column(
        String(30),
        nullable=False,
        default="FOLLOW_UP",
        comment="动作 FOLLOW_UP/PROMISE_UPDATE/ALTERNATIVE/ESCALATE",
    )
    content = Column(Text, nullable=False, comment="跟进内容")
    promised_date = Column(Date, comment="本次承诺到货日")
    previous_promised_date = Column(Date, comment="变更前承诺到货日")
    contact_person = Column(String(100), comment="供应商联系人")
    channel = Column(String(50), comment="跟进渠道 电话/微信/邮件/现场")
    created_by = Column(Integer, ForeignKey("users.id"), comment="记录人")
    created_by_name = Column(String(100), comment="记录人姓名")

    bottleneck_item = relationship(
        "LongLeadBottleneckItem", foreign_keys=[bottleneck_item_id]
    )

    __table_args__ = (
        Index("idx_llk_exp_item", "bottleneck_item_id"),
        Index("idx_llk_exp_project", "project_id"),
        Index("idx_llk_exp_tenant", "tenant_id"),
        {"comment": "长交期催料跟进日志"},
    )


class LongLeadPromiseHistory(Base, TimestampMixin):
    """承诺到货日变更历史（识别反复跳票）"""

    __tablename__ = "long_lead_promise_histories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    bottleneck_item_id = Column(
        Integer,
        ForeignKey("long_lead_bottleneck_items.id"),
        nullable=False,
        comment="缺料项ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    supplier_id = Column(Integer, ForeignKey("vendors.id"), comment="供应商ID")
    previous_date = Column(Date, comment="原承诺日")
    new_date = Column(Date, nullable=False, comment="新承诺日")
    slip_days = Column(Integer, default=0, comment="相对原承诺延误天数")
    reason = Column(Text, comment="变更原因")
    changed_by = Column(Integer, ForeignKey("users.id"), comment="变更人")
    expedite_log_id = Column(
        Integer, ForeignKey("long_lead_expedite_logs.id"), comment="关联催料日志"
    )

    __table_args__ = (
        Index("idx_llk_promise_item", "bottleneck_item_id"),
        Index("idx_llk_promise_supplier", "supplier_id"),
        Index("idx_llk_promise_tenant", "tenant_id"),
        {"comment": "长交期承诺到货日变更历史"},
    )


class LongLeadAlternativePlan(Base, TimestampMixin):
    """替代料方案"""

    __tablename__ = "long_lead_alternative_plans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    bottleneck_item_id = Column(
        Integer,
        ForeignKey("long_lead_bottleneck_items.id"),
        nullable=False,
        comment="缺料项ID",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    original_material_id = Column(
        Integer, ForeignKey("materials.id"), nullable=False, comment="原物料ID"
    )
    alternative_material_id = Column(
        Integer, ForeignKey("materials.id"), comment="替代物料ID"
    )
    alternative_material_code = Column(String(50), comment="替代物料编码")
    alternative_material_name = Column(String(200), comment="替代物料名称")
    alternative_supplier = Column(String(200), comment="替代供应商")
    expected_arrival_date = Column(Date, comment="替代方案预计到货日")
    status = Column(
        String(20),
        nullable=False,
        default="PROPOSED",
        comment="状态 PROPOSED/APPROVED/REJECTED/APPLIED",
    )
    description = Column(Text, comment="方案说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    __table_args__ = (
        Index("idx_llk_alt_item", "bottleneck_item_id"),
        Index("idx_llk_alt_project", "project_id"),
        Index("idx_llk_alt_tenant", "tenant_id"),
        {"comment": "长交期替代料方案"},
    )
