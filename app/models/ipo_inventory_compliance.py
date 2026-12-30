# -*- coding: utf-8 -*-
"""IPO 存货账实核查模型。

复用发运/签收（shipment_orders）、验收、物料库存与领料等运营表做只读扫描，
本模块仅落快照、核查发现与盘点账实差异留痕，不改写运营库存。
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
from sqlalchemy.dialects.mysql import LONGTEXT

from app.models.base import Base, TimestampMixin


class IpoInventoryTenantConfig(Base, TimestampMixin):
    """租户级存货合规阈值配置。"""

    __tablename__ = "ipo_inventory_tenant_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_ipo_inv_cfg_tenant"),
        {"comment": "IPO存货合规租户阈值"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    overdue_days_threshold = Column(
        Integer, nullable=False, default=180, comment="发出商品超期天数阈值"
    )
    over_bom_pct_threshold = Column(
        Numeric(8, 4),
        nullable=False,
        default=0.15,
        comment="领料超BOM阈值（0~1）",
    )
    stale_days_180 = Column(
        Integer, nullable=False, default=180, comment="呆滞无动销天数(短期)"
    )
    stale_days_365 = Column(
        Integer, nullable=False, default=365, comment="呆滞无动销天数(长期)"
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")


class IpoInventoryAuditSnapshot(Base, TimestampMixin):
    """存货合规盘点快照（发出商品/呆滞/耗用异常汇总）。"""

    __tablename__ = "ipo_inventory_audit_snapshots"
    __table_args__ = (
        UniqueConstraint("tenant_id", "snapshot_no", name="uq_ipo_inv_snap_no"),
        Index("ix_ipo_inv_snap_as_of", "tenant_id", "as_of_date"),
        Index("ix_ipo_inv_snap_status", "tenant_id", "status"),
        {"comment": "IPO存货合规核查快照"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    snapshot_no = Column(String(40), nullable=False, comment="快照编号")
    as_of_date = Column(Date, nullable=False, comment="核查截止日")
    status = Column(
        String(24),
        nullable=False,
        default="READY",
        comment="状态: READY/LOCKED",
    )
    shipped_balance = Column(
        Numeric(14, 2), nullable=False, default=0, comment="发出商品余额"
    )
    overdue_count = Column(
        Integer, nullable=False, default=0, comment="发出商品超期项数"
    )
    stale_ratio = Column(
        Numeric(8, 4), nullable=False, default=0, comment="呆滞存货金额占比"
    )
    variance_count = Column(
        Integer, nullable=False, default=0, comment="账实差异项数"
    )
    consumption_alert_count = Column(
        Integer, nullable=False, default=0, comment="项目异常耗用红灯数"
    )
    finding_count = Column(
        Integer, nullable=False, default=0, comment="核查发现总行数"
    )
    notes = Column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注"
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class IpoInventoryAuditFinding(Base, TimestampMixin):
    """存货合规核查发现明细。"""

    __tablename__ = "ipo_inventory_audit_findings"
    __table_args__ = (
        Index("ix_ipo_inv_find_snap", "tenant_id", "snapshot_id"),
        Index("ix_ipo_inv_find_cat", "tenant_id", "category"),
        Index("ix_ipo_inv_find_red", "tenant_id", "is_red_flag"),
        {"comment": "IPO存货合规核查发现"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    snapshot_id = Column(
        Integer,
        ForeignKey("ipo_inventory_audit_snapshots.id"),
        nullable=False,
        comment="快照ID",
    )
    category = Column(
        String(40),
        nullable=False,
        comment=(
            "类别: SHIPPED_OVERDUE/STALE_STOCK/IN_TRANSIT/"
            "OVER_BOM/ORPHAN_ISSUE/POST_CLOSE_ISSUE/CROSS_PROJECT"
        ),
    )
    aging_bucket = Column(
        String(16),
        nullable=True,
        comment="库龄段: 0_6M/6_12M/1_2Y/OVER_2Y",
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True)
    ref_type = Column(String(40), nullable=True, comment="来源类型")
    ref_id = Column(Integer, nullable=True, comment="来源ID")
    ref_no = Column(String(80), nullable=True, comment="来源单号")
    title = Column(String(300), nullable=False, comment="标题")
    project_code = Column(String(40), nullable=True, comment="项目编码快照")
    customer_name = Column(String(200), nullable=True, comment="客户名称快照")
    material_code = Column(String(50), nullable=True, comment="物料编码快照")
    material_name = Column(String(200), nullable=True, comment="物料名称快照")
    qty = Column(Numeric(14, 4), nullable=True, comment="数量")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    aging_days = Column(Integer, nullable=True, comment="库龄/超期天数")
    is_red_flag = Column(Boolean, nullable=False, default=False, comment="是否红灯")
    impairment_hint = Column(
        Numeric(14, 2), nullable=True, comment="跌价减值风险提示金额"
    )
    detail = Column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="明细说明"
    )


class IpoStocktakeVariance(Base, TimestampMixin):
    """盘点账实差异留痕（盘盈/盘亏）。"""

    __tablename__ = "ipo_stocktake_variances"
    __table_args__ = (
        UniqueConstraint("tenant_id", "variance_no", name="uq_ipo_stk_var_no"),
        Index("ix_ipo_stk_var_status", "tenant_id", "status"),
        Index("ix_ipo_stk_var_material", "tenant_id", "material_id"),
        {"comment": "IPO存货盘点账实差异"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    variance_no = Column(String(40), nullable=False, comment="差异单号")
    snapshot_id = Column(
        Integer,
        ForeignKey("ipo_inventory_audit_snapshots.id"),
        nullable=True,
        comment="关联快照ID",
    )
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True)
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    location = Column(String(100), nullable=True, comment="仓位")
    book_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="账面数量")
    count_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="实盘数量")
    diff_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="差异数量")
    unit_price = Column(Numeric(12, 4), nullable=False, default=0, comment="单价")
    diff_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="差异金额(正盘盈负盘亏)"
    )
    reason = Column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="差异原因"
    )
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="状态: OPEN/EXPLAINED/CLOSED",
    )
    count_date = Column(Date, nullable=True, comment="盘点日期")
    closed_at = Column(DateTime, nullable=True, comment="闭环时间")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    notes = Column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注"
    )
