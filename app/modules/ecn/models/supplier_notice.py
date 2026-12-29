# -*- coding: utf-8 -*-
"""ECN 外协/供应商换图签收确认单。"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin

# 状态常量
NOTICE_DRAFT = "DRAFT"
NOTICE_SENT = "SENT"
NOTICE_ACKNOWLEDGED = "ACKNOWLEDGED"
NOTICE_OVERDUE = "OVERDUE"
NOTICE_CANCELLED = "CANCELLED"

NOTICE_STATUSES = (
    NOTICE_DRAFT,
    NOTICE_SENT,
    NOTICE_ACKNOWLEDGED,
    NOTICE_OVERDUE,
    NOTICE_CANCELLED,
)


class EcnSupplierChangeNotice(Base, TimestampMixin):
    """外协/供应商变更通知单（换图签收确认）。

    ECN 涉及外协件/采购件改图时生成，记录发送、签收与停旧启新生效留痕，
    避免外协厂继续按旧图加工。
    """

    __tablename__ = "ecn_supplier_change_notices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    notice_no = Column(String(50), nullable=False, comment="通知单号")
    ecn_id = Column(Integer, ForeignKey("ecn.id"), nullable=False, comment="ECN ID")

    supplier_id = Column(Integer, ForeignKey("vendors.id"), comment="供应商ID")
    supplier_name = Column(String(200), comment="供应商名称")
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id"), comment="采购订单ID")
    purchase_order_no = Column(String(50), comment="采购订单号")
    outsourcing_order_id = Column(Integer, comment="外协订单ID")
    outsourcing_order_no = Column(String(50), comment="外协订单号")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    material_code = Column(String(50), comment="物料编码")
    material_name = Column(String(200), comment="物料名称")

    old_drawing_version = Column(String(50), comment="旧图版本")
    new_drawing_version = Column(String(50), comment="新图版本")
    drawing_no = Column(String(100), comment="图号")

    status = Column(
        String(20),
        default=NOTICE_DRAFT,
        comment="状态: DRAFT/SENT/ACKNOWLEDGED/OVERDUE/CANCELLED",
    )
    sent_at = Column(DateTime, comment="发送时间")
    due_at = Column(DateTime, comment="签收截止时间")
    acknowledged_at = Column(DateTime, comment="供应商签收确认时间")
    acknowledged_by_name = Column(String(100), comment="确认人")
    ack_remark = Column(Text, comment="确认备注")

    stop_old_effective_at = Column(DateTime, comment="停用旧图生效时间")
    start_new_effective_at = Column(DateTime, comment="启用新图生效时间")

    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")

    ecn = relationship("Ecn")
    supplier = relationship("Vendor", foreign_keys=[supplier_id])
    purchase_order = relationship("PurchaseOrder", foreign_keys=[purchase_order_id])
    creator = relationship("User", foreign_keys=[created_by])

    __table_args__ = (
        Index("uq_ecn_scn_notice_no", "notice_no", unique=True),
        Index("idx_ecn_scn_ecn", "ecn_id"),
        Index("idx_ecn_scn_supplier", "supplier_id"),
        Index("idx_ecn_scn_status", "status"),
        Index("idx_ecn_scn_tenant", "tenant_id"),
        {"comment": "ECN外协/供应商换图签收确认单"},
    )

    def __repr__(self):
        return f"<EcnSupplierChangeNotice {self.notice_no}>"
