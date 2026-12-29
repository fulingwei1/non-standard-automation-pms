# -*- coding: utf-8 -*-
"""
采购三方比价门禁与历史价格公允性预警模型

独立模块，专责询比价台账、三方比价/单一来源特批、历史价偏离红线与 IPO 核查底稿。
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


class PpfConfig(Base, TimestampMixin):
    """租户级采购比价公允性配置"""

    __tablename__ = "ppf_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    comparison_threshold_amount = Column(
        Numeric(14, 2),
        nullable=False,
        default=10000,
        comment="强制三方比价金额门槛",
    )
    min_quote_count = Column(
        Integer, nullable=False, default=3, comment="最低有效报价家数"
    )
    deviation_ratio_threshold = Column(
        Numeric(8, 4),
        nullable=False,
        default=0.10,
        comment="相对历史均价偏离红线比例",
    )
    require_premium_on_non_lowest = Column(
        Boolean, nullable=False, default=True, comment="非最低价中标是否强制溢价说明"
    )
    is_active = Column(Boolean, default=True, comment="是否启用")
    remark = Column(Text, comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="更新人")

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_ppf_config_tenant"),
        Index("idx_ppf_config_tenant", "tenant_id"),
        {"comment": "采购比价公允性配置"},
    )


class PpfRfq(Base, TimestampMixin):
    """采购询比价单"""

    __tablename__ = "ppf_rfqs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    rfq_no = Column(String(50), nullable=False, comment="询比价单号")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    material_name = Column(String(200), nullable=False, comment="物料名称")
    specification = Column(String(500), comment="规格型号")
    quantity = Column(Numeric(12, 4), nullable=False, default=1, comment="采购数量")
    estimated_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="预估采购金额"
    )
    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/QUOTING/PENDING_SINGLE_SOURCE/PENDING_PREMIUM/AWARDED/CANCELLED",
    )
    is_single_source = Column(Boolean, nullable=False, default=False, comment="是否单一来源")
    single_source_reason = Column(Text, comment="单一来源/指定品牌理由")
    single_source_approval_status = Column(
        String(20),
        nullable=False,
        default="NONE",
        comment="NONE/PENDING/APPROVED/REJECTED",
    )
    awarded_quote_id = Column(Integer, comment="定标报价ID")
    premium_reason = Column(Text, comment="溢价/非最低价说明")
    premium_approval_status = Column(
        String(20),
        nullable=False,
        default="NONE",
        comment="NONE/PENDING/APPROVED/REJECTED",
    )
    award_unit_price = Column(Numeric(14, 4), comment="定标未税单价")
    award_amount = Column(Numeric(14, 2), comment="定标金额")
    deviation_ratio = Column(Numeric(8, 4), comment="相对历史均价偏离比例")
    is_lowest_award = Column(Boolean, comment="是否最低价中标")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    awarded_by = Column(Integer, ForeignKey("users.id"), comment="定标人")
    awarded_at = Column(DateTime, comment="定标时间")
    # 售前核价联动（可选）
    presale_ticket_id = Column(
        Integer, ForeignKey("presale_support_ticket.id"), comment="售前工单ID"
    )
    presale_solution_id = Column(
        Integer, ForeignKey("presale_solution.id"), comment="售前方案ID"
    )
    cost_line_key = Column(String(120), comment="核价行稳定键")
    source_type = Column(String(30), comment="来源类型 PRESALE/PURCHASE")
    quote_valid_until = Column(Date, comment="定标报价有效期")

    quotes = relationship(
        "PpfQuote",
        back_populates="rfq",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "rfq_no", name="uq_ppf_rfq_tenant_no"),
        Index("idx_ppf_rfq_tenant_status", "tenant_id", "status"),
        Index("idx_ppf_rfq_material", "material_code"),
        Index("idx_ppf_rfq_project", "project_id"),
        Index("idx_ppf_rfq_presale_ticket", "tenant_id", "presale_ticket_id"),
        Index("idx_ppf_rfq_cost_line", "tenant_id", "cost_line_key"),
        {"comment": "采购询比价单"},
    )


class PpfQuote(Base, TimestampMixin):
    """询比价供应商报价行"""

    __tablename__ = "ppf_quotes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    rfq_id = Column(
        Integer, ForeignKey("ppf_rfqs.id"), nullable=False, comment="询比价单ID"
    )
    supplier_id = Column(Integer, ForeignKey("vendors.id"), comment="供应商ID")
    supplier_name = Column(String(200), nullable=False, comment="供应商名称")
    unit_price_untaxed = Column(
        Numeric(14, 4), nullable=False, default=0, comment="未税单价"
    )
    unit_price_taxed = Column(
        Numeric(14, 4), nullable=False, default=0, comment="含税单价"
    )
    tax_rate = Column(Numeric(5, 2), nullable=False, default=13, comment="税率(%)")
    delivery_days = Column(Integer, comment="交期(天)")
    payment_terms = Column(String(200), comment="付款条件")
    brand_model = Column(String(200), comment="品牌型号")
    is_valid = Column(Boolean, nullable=False, default=True, comment="是否有效报价")
    quoted_at = Column(Date, comment="报价日期")
    valid_until = Column(Date, comment="报价有效期")
    remark = Column(Text, comment="备注")

    rfq = relationship("PpfRfq", back_populates="quotes")

    __table_args__ = (
        Index("idx_ppf_quote_rfq", "rfq_id"),
        Index("idx_ppf_quote_tenant", "tenant_id"),
        Index("idx_ppf_quote_supplier", "supplier_id"),
        {"comment": "询比价供应商报价"},
    )


class PpfHistoryPrice(Base, TimestampMixin):
    """物料历史成交价格库（按编码/规格汇总）"""

    __tablename__ = "ppf_history_prices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    material_id = Column(Integer, ForeignKey("materials.id"), comment="物料ID")
    material_code = Column(String(50), nullable=False, comment="物料编码")
    specification = Column(String(500), nullable=False, default="", comment="规格型号")
    material_name = Column(String(200), comment="物料名称")
    min_unit_price = Column(Numeric(14, 4), nullable=False, default=0, comment="历史最低价")
    weighted_avg_price = Column(
        Numeric(14, 4), nullable=False, default=0, comment="加权均价"
    )
    latest_unit_price = Column(
        Numeric(14, 4), nullable=False, default=0, comment="最近成交价"
    )
    deal_count = Column(Integer, nullable=False, default=0, comment="成交笔数")
    total_quantity = Column(Numeric(14, 4), nullable=False, default=0, comment="累计数量")
    last_deal_date = Column(Date, comment="最近成交日")
    source = Column(String(30), default="PO_AND_AWARD", comment="汇总来源")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "material_code",
            "specification",
            name="uq_ppf_history_material_spec",
        ),
        Index("idx_ppf_hist_tenant_code", "tenant_id", "material_code"),
        {"comment": "采购历史成交价格库"},
    )


class PpfApproval(Base, TimestampMixin):
    """单一来源 / 溢价升级审批队列"""

    __tablename__ = "ppf_approvals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    rfq_id = Column(
        Integer, ForeignKey("ppf_rfqs.id"), nullable=False, comment="询比价单ID"
    )
    approval_type = Column(
        String(30),
        nullable=False,
        comment="SINGLE_SOURCE / PREMIUM_DEVIATION",
    )
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/REJECTED",
    )
    reason = Column(Text, nullable=False, comment="申请理由")
    requested_by = Column(Integer, ForeignKey("users.id"), comment="申请人")
    decided_by = Column(Integer, ForeignKey("users.id"), comment="审批人")
    decided_at = Column(DateTime, comment="审批时间")
    decision_note = Column(Text, comment="审批意见")
    snapshot_json = Column(Text, comment="提交时快照JSON")

    __table_args__ = (
        Index("idx_ppf_approval_tenant_status", "tenant_id", "status"),
        Index("idx_ppf_approval_rfq", "rfq_id"),
        {"comment": "采购比价特批审批"},
    )


class PpfAuditLog(Base):
    """不可变审计日志（无 updated_at，禁止业务更新）"""

    __tablename__ = "ppf_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    rfq_id = Column(Integer, comment="询比价单ID")
    action = Column(String(50), nullable=False, comment="动作编码")
    actor_id = Column(Integer, ForeignKey("users.id"), comment="操作人")
    detail = Column(Text, comment="详情JSON/文本")
    created_at = Column(DateTime, nullable=False, comment="创建时间")

    __table_args__ = (
        Index("idx_ppf_audit_tenant_rfq", "tenant_id", "rfq_id"),
        Index("idx_ppf_audit_action", "action"),
        {"comment": "采购比价公允性不可变审计日志"},
    )
