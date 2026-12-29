# -*- coding: utf-8 -*-
"""
供应商交期质量绩效与 IPO 集中度核查（独立模块）。

表名使用 supplier_perf_*，避免与既有 supplier_performances 冲突。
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


class SupplierPerfProfile(Base, TimestampMixin):
    """供应商准入、资质年审与关联方标记。"""

    __tablename__ = "supplier_perf_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, nullable=False, comment="租户ID")
    vendor_id = Column(
        Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商ID"
    )

    admission_status = Column(
        String(20), nullable=False, default="PENDING", comment="准入状态"
    )
    cooperation_status = Column(
        String(20), nullable=False, default="ACTIVE", comment="合作状态"
    )

    is_related_party = Column(Boolean, nullable=False, default=False, comment="是否关联方")
    related_party_type = Column(String(40), comment="关联方类型")
    related_party_note = Column(Text, comment="关联方核查备注")

    business_license_expiry = Column(Date, comment="营业执照有效期")
    iso_cert_expiry = Column(Date, comment="ISO认证到期日")
    industry_cert_expiry = Column(Date, comment="行业认证到期日")
    qualification_remark = Column(Text, comment="资质备注")
    last_annual_review_date = Column(Date, comment="最近年审日期")
    next_annual_review_date = Column(Date, comment="下次年审日期")

    approved_by = Column(Integer, comment="准入审批人")
    approved_at = Column(DateTime, comment="准入审批时间")
    created_by = Column(Integer, comment="创建人")
    remark = Column(Text, comment="备注")

    vendor = relationship("Vendor", foreign_keys=[vendor_id])

    __table_args__ = (
        UniqueConstraint("tenant_id", "vendor_id", name="uq_supplier_perf_profile"),
        Index("idx_supplier_perf_profile_tenant", "tenant_id"),
        Index("idx_supplier_perf_profile_vendor", "vendor_id"),
        Index("idx_supplier_perf_profile_related", "is_related_party"),
        Index("idx_supplier_perf_profile_coop", "cooperation_status"),
        {"sqlite_autoincrement": True},
    )


class SupplierPerfWeightConfig(Base, TimestampMixin):
    """绩效权重与 IPO 集中度红线配置（每租户一行）。"""

    __tablename__ = "supplier_perf_weight_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, nullable=False, unique=True, comment="租户ID")

    otd_weight = Column(Numeric(5, 2), nullable=False, default=30, comment="OTD权重")
    iqc_weight = Column(Numeric(5, 2), nullable=False, default=30, comment="IQC权重")
    price_weight = Column(Numeric(5, 2), nullable=False, default=20, comment="价格权重")
    response_weight = Column(
        Numeric(5, 2), nullable=False, default=20, comment="响应权重"
    )

    grade_a_min = Column(Numeric(5, 2), nullable=False, default=85, comment="A级下限")
    grade_b_min = Column(Numeric(5, 2), nullable=False, default=70, comment="B级下限")
    grade_c_min = Column(Numeric(5, 2), nullable=False, default=55, comment="C级下限")

    single_vendor_redline_pct = Column(
        Numeric(5, 2), nullable=False, default=30, comment="单家集中度红线%"
    )
    top5_redline_pct = Column(
        Numeric(5, 2), nullable=False, default=70, comment="前五集中度红线%"
    )
    cert_warn_days = Column(Integer, nullable=False, default=30, comment="资质预警天数")
    price_anomaly_ratio = Column(
        Numeric(5, 2), nullable=False, default=1.3, comment="单价异常波动倍率"
    )

    updated_by = Column(Integer, comment="更新人")
    remark = Column(Text, comment="备注")

    __table_args__ = (
        Index("idx_supplier_perf_weight_tenant", "tenant_id"),
        {"sqlite_autoincrement": True},
    )


class SupplierPerfPeriodScore(Base, TimestampMixin):
    """期间绩效评分快照（红黑榜数据源）。"""

    __tablename__ = "supplier_perf_period_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, nullable=False, comment="租户ID")
    vendor_id = Column(
        Integer, ForeignKey("vendors.id"), nullable=False, comment="供应商ID"
    )

    period_type = Column(String(10), nullable=False, default="MONTH", comment="期间类型")
    period_key = Column(String(20), nullable=False, comment="期间键 YYYY-MM/YYYY")
    period_start = Column(Date, nullable=False, comment="期间开始")
    period_end = Column(Date, nullable=False, comment="期间结束")

    total_orders = Column(Integer, nullable=False, default=0, comment="订单数")
    on_time_orders = Column(Integer, nullable=False, default=0, comment="准时订单数")
    late_orders = Column(Integer, nullable=False, default=0, comment="延误订单数")
    otd_rate = Column(Numeric(7, 4), nullable=False, default=0, comment="准时交货率")
    avg_delay_days = Column(Numeric(8, 2), nullable=False, default=0, comment="平均延误天")

    qualified_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="合格数量")
    rejected_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="不合格数量")
    iqc_pass_rate = Column(Numeric(7, 4), nullable=False, default=0, comment="来料合格率")
    claim_count = Column(Integer, nullable=False, default=0, comment="质量索赔次数")
    rework_count = Column(Integer, nullable=False, default=0, comment="返工次数")

    price_score = Column(Numeric(7, 2), nullable=False, default=0, comment="价格得分")
    response_score = Column(Numeric(7, 2), nullable=False, default=0, comment="响应得分")
    overall_score = Column(Numeric(7, 2), nullable=False, default=0, comment="综合得分")
    grade = Column(String(1), nullable=False, default="D", comment="等级 A/B/C/D")
    rank_no = Column(Integer, comment="排名")

    status = Column(String(20), nullable=False, default="CALCULATED", comment="状态")
    calculated_at = Column(DateTime, comment="计算时间")
    calculated_by = Column(Integer, comment="计算人")

    vendor = relationship("Vendor", foreign_keys=[vendor_id])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "vendor_id",
            "period_type",
            "period_key",
            name="uq_supplier_perf_period_score",
        ),
        Index("idx_supplier_perf_score_tenant", "tenant_id"),
        Index("idx_supplier_perf_score_period", "period_type", "period_key"),
        Index("idx_supplier_perf_score_grade", "grade"),
        {"sqlite_autoincrement": True},
    )
