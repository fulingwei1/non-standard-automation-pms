# -*- coding: utf-8 -*-
"""
车间移动端专用模型：催料留痕、异常现场照片。
"""
from datetime import datetime

from sqlalchemy import (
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

from app.models.base import Base, TimestampMixin


class MobileWorkshopExpediteRequest(Base, TimestampMixin):
    """移动端扫码缺料一键催料留痕"""

    __tablename__ = "mobile_workshop_expedite_requests"
    __table_args__ = (
        Index("idx_mw_expedite_tenant", "tenant_id"),
        Index("idx_mw_expedite_shortage", "shortage_report_id"),
        Index("idx_mw_expedite_status", "status"),
        Index("idx_mw_expedite_wo", "work_order_id"),
        {"comment": "车间移动端催料留痕"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    request_no = Column(String(50), unique=True, nullable=False, comment="催料单号")

    shortage_report_id = Column(
        Integer, ForeignKey("shortage_reports.id"), nullable=False, comment="缺料上报ID"
    )
    expedite_record_id = Column(
        Integer, ForeignKey("expedite_records.id"), nullable=True, comment="齐套催货记录ID"
    )
    work_order_id = Column(Integer, ForeignKey("work_order.id"), nullable=True, comment="工单ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, comment="物料ID")

    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    shortage_qty = Column(Numeric(10, 4), nullable=False, comment="急需数量")
    expected_arrival_date = Column(Date, nullable=True, comment="期望到货时间")

    purchase_order_id = Column(
        Integer, ForeignKey("purchase_orders.id"), nullable=True, comment="关联未清采购订单"
    )
    purchase_order_no = Column(String(50), nullable=True, comment="采购订单号")
    purchaser_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="采购员ID")
    purchaser_name = Column(String(100), nullable=True, comment="采购员姓名")

    urgency_level = Column(String(20), default="URGENT", comment="紧急程度")
    status = Column(
        String(20),
        default="PENDING",
        comment="催料状态: PENDING/NOTIFIED/IN_PROGRESS/RESOLVED/CLOSED",
    )
    notify_status = Column(String(20), default="PENDING", comment="通知状态")
    remark = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")


class MobileExceptionPhoto(Base, TimestampMixin):
    """车间异常现场照片附件"""

    __tablename__ = "mobile_exception_photos"
    __table_args__ = (
        Index("idx_mw_photo_tenant", "tenant_id"),
        Index("idx_mw_photo_exception", "exception_id"),
        {"comment": "车间移动端异常现场照片"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    exception_id = Column(
        Integer, ForeignKey("production_exception.id"), nullable=True, comment="异常单ID"
    )
    original_filename = Column(String(255), nullable=False, comment="原始文件名")
    stored_filename = Column(String(255), nullable=False, comment="存储文件名")
    relative_path = Column(String(500), nullable=False, comment="相对安全路径")
    content_type = Column(String(100), nullable=False, comment="MIME类型")
    file_size = Column(Integer, nullable=False, comment="文件大小(字节)")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="上传人")
    uploaded_at = Column(DateTime, nullable=False, default=datetime.now, comment="上传时间")
    is_active = Column(Integer, default=1, nullable=False, comment="是否有效")
