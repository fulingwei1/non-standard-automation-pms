# -*- coding: utf-8 -*-
"""BOM 换版影响在途采购处理清单模型（F06）。"""

from sqlalchemy import (
    Column,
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


class BomChangePurchaseImpact(Base, TimestampMixin):
    """BOM 变更影响采购处理清单。

    BOM 换版发布后自动扫描在途采购单生成，标注需取消/改量/通知换图/呆滞风险。
    """

    __tablename__ = "bom_change_purchase_impacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")

    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    old_bom_id = Column(Integer, ForeignKey("bom_headers.id"), nullable=False, comment="旧版BOM")
    new_bom_id = Column(Integer, ForeignKey("bom_headers.id"), nullable=False, comment="新版BOM")
    bom_no = Column(String(50), comment="BOM编号")
    old_version = Column(String(20), comment="旧版本号")
    new_version = Column(String(20), comment="新版本号")

    purchase_order_id = Column(
        Integer, ForeignKey("purchase_orders.id"), nullable=True, comment="受影响采购单"
    )
    purchase_order_no = Column(String(50), comment="采购单号")
    purchase_order_item_id = Column(
        Integer, ForeignKey("purchase_order_items.id"), nullable=True, comment="采购明细行"
    )
    supplier_id = Column(Integer, ForeignKey("vendors.id"), comment="供应商ID")

    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    material_code = Column(String(50), comment="物料编码")
    material_name = Column(String(200), comment="物料名称")

    impact_action = Column(
        String(40),
        nullable=False,
        comment="处置建议: NEED_CANCEL/NEED_QTY_CHANGE/NEED_NOTIFY_DRAWING/OBSOLETE_RISK",
    )
    change_type = Column(String(20), comment="变更类型: ADDED/REMOVED/CHANGED")
    ordered_qty = Column(Numeric(10, 4), default=0, comment="已订购数量")
    received_qty = Column(Numeric(10, 4), default=0, comment="已入库数量")
    open_qty = Column(Numeric(10, 4), default=0, comment="在途未入库数量")
    old_quantity = Column(Numeric(10, 4), comment="旧BOM需求数量")
    new_quantity = Column(Numeric(10, 4), comment="新BOM需求数量")
    potential_obsolete_qty = Column(Numeric(10, 4), default=0, comment="潜在呆滞数量")
    potential_obsolete_amount = Column(Numeric(14, 2), default=0, comment="潜在呆滞金额")

    status = Column(
        String(20),
        default="OPEN",
        comment="处理状态: OPEN/IN_PROGRESS/RESOLVED/IGNORED",
    )
    detail = Column(Text, comment="明细说明JSON/文本")
    notified_at = Column(DateTime, comment="通知发送时间")
    resolved_at = Column(DateTime, comment="关闭时间")
    resolved_by = Column(Integer, ForeignKey("users.id"), comment="关闭人")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")

    old_bom = relationship("BomHeader", foreign_keys=[old_bom_id])
    new_bom = relationship("BomHeader", foreign_keys=[new_bom_id])
    purchase_order = relationship("PurchaseOrder", foreign_keys=[purchase_order_id])

    __table_args__ = (
        Index("idx_bcpi_new_bom", "new_bom_id"),
        Index("idx_bcpi_old_bom", "old_bom_id"),
        Index("idx_bcpi_project", "project_id"),
        Index("idx_bcpi_po", "purchase_order_id"),
        Index("idx_bcpi_status", "status"),
        {"comment": "BOM换版影响在途采购处理清单"},
    )
