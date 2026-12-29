# -*- coding: utf-8 -*-
"""设备/测试仪器台账、计量校准与研发/生产折旧分摊模型。"""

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


class CalibrationAsset(Base, TimestampMixin):
    """设备 / 测试仪器 / 工装治具台账。"""

    __tablename__ = "ecd_calibration_assets"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    asset_no = Column(String(64), nullable=False, comment="资产编号")
    name = Column(String(200), nullable=False, comment="名称")
    category = Column(
        String(32),
        nullable=False,
        default="INSTRUMENT",
        comment="类别: EQUIPMENT/INSTRUMENT/FIXTURE",
    )
    ownership_type = Column(
        String(32),
        nullable=False,
        comment="归属: RD_ONLY/PRODUCTION_ONLY/SHARED",
    )
    original_value = Column(Numeric(14, 2), nullable=False, comment="原值")
    residual_rate = Column(Numeric(8, 6), nullable=False, default=0, comment="残值率")
    depreciation_years = Column(Integer, nullable=False, comment="折旧年限(年)")
    calibration_cycle_days = Column(Integer, nullable=False, default=365, comment="校准周期天数")
    last_calibration_date = Column(Date, nullable=True, comment="上次校准日")
    calibration_valid_until = Column(Date, nullable=True, comment="校准有效期至")
    status = Column(
        String(32),
        nullable=False,
        default="AVAILABLE",
        comment="状态: AVAILABLE/WARNING/CALIBRATION_EXPIRED/RETIRED",
    )
    is_locked = Column(Boolean, nullable=False, default=False, comment="过期锁定")
    remark = Column(Text, nullable=True, comment="备注")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")

    certificates = relationship("CalibrationCertificate", back_populates="asset")
    audit_logs = relationship("CalibrationAuditLog", back_populates="asset")
    machine_hours = relationship("EquipmentMachineHour", back_populates="asset")
    allocations = relationship("DepreciationAllocation", back_populates="asset")

    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_no", name="uq_ecd_asset_no"),
        Index("ix_ecd_assets_tenant_status", "tenant_id", "status"),
        Index("ix_ecd_assets_valid_until", "tenant_id", "calibration_valid_until"),
        {"comment": "计量校准设备台账"},
    )


class CalibrationCertificate(Base, TimestampMixin):
    """校准证书上传记录。"""

    __tablename__ = "ecd_calibration_certificates"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    asset_id = Column(
        Integer,
        ForeignKey("ecd_calibration_assets.id"),
        nullable=False,
        comment="台账设备ID",
    )
    certificate_no = Column(String(100), nullable=False, comment="证书编号")
    file_url = Column(String(500), nullable=True, comment="证书文件路径/URL")
    calibrated_at = Column(Date, nullable=False, comment="校准日期")
    valid_until = Column(Date, nullable=False, comment="有效期至")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="上传人")
    note = Column(String(500), nullable=True, comment="备注")

    asset = relationship("CalibrationAsset", back_populates="certificates")

    __table_args__ = (
        Index("ix_ecd_cert_asset", "tenant_id", "asset_id"),
        {"comment": "校准证书"},
    )


class CalibrationAuditLog(Base):
    """校准与使用拦截审计留痕。"""

    __tablename__ = "ecd_calibration_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    asset_id = Column(
        Integer,
        ForeignKey("ecd_calibration_assets.id"),
        nullable=False,
        comment="台账设备ID",
    )
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="操作人")
    action = Column(String(64), nullable=False, comment="动作")
    detail = Column(Text, nullable=True, comment="详情")
    created_at = Column(DateTime, nullable=False, comment="创建时间")

    asset = relationship("CalibrationAsset", back_populates="audit_logs")

    __table_args__ = (
        Index("ix_ecd_audit_asset", "tenant_id", "asset_id", "created_at"),
        {"comment": "校准审计日志"},
    )


class EquipmentMachineHour(Base, TimestampMixin):
    """共用设备机时登记。"""

    __tablename__ = "ecd_equipment_machine_hours"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    asset_id = Column(
        Integer,
        ForeignKey("ecd_calibration_assets.id"),
        nullable=False,
        comment="台账设备ID",
    )
    period = Column(String(7), nullable=False, comment="归属月 YYYY-MM")
    target_type = Column(
        String(32),
        nullable=False,
        comment="对象类型: RD_PROJECT/PRODUCTION_PROJECT",
    )
    target_id = Column(Integer, nullable=True, comment="对象ID")
    target_code = Column(String(64), nullable=False, comment="对象编码")
    target_name = Column(String(200), nullable=True, comment="对象名称")
    hours = Column(Numeric(14, 4), nullable=False, comment="机时(小时)")
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="登记人")
    note = Column(String(500), nullable=True, comment="备注")

    asset = relationship("CalibrationAsset", back_populates="machine_hours")

    __table_args__ = (
        Index("ix_ecd_hours_period", "tenant_id", "period", "asset_id"),
        {"comment": "设备机时登记"},
    )


class DepreciationAllocation(Base, TimestampMixin):
    """月度折旧分摊底稿头。"""

    __tablename__ = "ecd_depreciation_allocations"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    asset_id = Column(
        Integer,
        ForeignKey("ecd_calibration_assets.id"),
        nullable=False,
        comment="台账设备ID",
    )
    period = Column(String(7), nullable=False, comment="归属月 YYYY-MM")
    monthly_depreciation = Column(Numeric(14, 2), nullable=False, comment="月折旧额")
    rd_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="研发折旧费")
    production_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="制造费用-折旧费"
    )
    rd_hours = Column(Numeric(14, 4), nullable=False, default=0, comment="研发机时合计")
    production_hours = Column(
        Numeric(14, 4), nullable=False, default=0, comment="生产机时合计"
    )
    total_hours = Column(Numeric(14, 4), nullable=False, default=0, comment="机时合计")
    generated_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="生成人")

    asset = relationship("CalibrationAsset", back_populates="allocations")
    lines = relationship(
        "DepreciationAllocationLine",
        back_populates="allocation",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_id", "period", name="uq_ecd_depr_period"),
        Index("ix_ecd_depr_period", "tenant_id", "period"),
        {"comment": "月度折旧分摊底稿"},
    )


class DepreciationAllocationLine(Base, TimestampMixin):
    """月度折旧分摊明细行。"""

    __tablename__ = "ecd_depreciation_allocation_lines"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    allocation_id = Column(
        Integer,
        ForeignKey("ecd_depreciation_allocations.id"),
        nullable=False,
        comment="分摊头ID",
    )
    target_type = Column(String(32), nullable=False, comment="对象类型")
    target_id = Column(Integer, nullable=True, comment="对象ID")
    target_code = Column(String(64), nullable=False, comment="对象编码")
    target_name = Column(String(200), nullable=True, comment="对象名称")
    hours = Column(Numeric(14, 4), nullable=False, default=0, comment="机时")
    amount = Column(Numeric(14, 2), nullable=False, comment="分摊金额")
    expense_type = Column(
        String(32),
        nullable=False,
        comment="费用类型: RD_DEPRECIATION/MFG_DEPRECIATION",
    )

    allocation = relationship("DepreciationAllocation", back_populates="lines")

    __table_args__ = (
        Index("ix_ecd_depr_line_alloc", "tenant_id", "allocation_id"),
        {"comment": "月度折旧分摊明细"},
    )
