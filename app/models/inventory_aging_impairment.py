"""存货库龄分析与呆滞料跌价准备 — 独立账表。

读取 material_stock 快照生成不可变测算底稿；不改写运营库存台账。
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


class InvAgingPolicy(Base, TimestampMixin):
    """按存货类别 + 库龄段的计提比例政策。"""

    __tablename__ = "inv_aging_policy"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "inventory_class",
            "aging_bucket",
            name="uq_inv_aging_policy",
        ),
        Index("ix_inv_aging_policy_tenant", "tenant_id"),
        {"comment": "存货跌价准备计提政策"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    inventory_class = Column(
        String(32),
        nullable=False,
        comment="存货类别: RAW_MATERIAL/WIP/SEMI_FINISHED/GOODS_SHIPPED/FINISHED_GOODS",
    )
    aging_bucket = Column(
        String(16),
        nullable=False,
        comment="库龄段: 0_90/91_180/181_365/1_2Y/OVER_2Y",
    )
    rate = Column(
        Numeric(8, 4),
        nullable=False,
        default=0,
        comment="计提比例 0~1",
    )
    method = Column(
        String(16),
        nullable=False,
        default="MAX",
        comment="测算方法: RATE/NRV/MAX",
    )
    is_active = Column(Boolean, nullable=False, default=True)
    remark = Column(String(200), nullable=False, default="")


class InvAgingWorksheet(Base, TimestampMixin):
    """会计期间跌价准备测算底稿（确认后不可变）。"""

    __tablename__ = "inv_aging_worksheet"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "period",
            "version",
            name="uq_inv_aging_worksheet_ver",
        ),
        Index("ix_inv_aging_ws_tenant_period", "tenant_id", "period"),
        {"comment": "存货跌价准备测算底稿"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    version = Column(Integer, nullable=False, default=1)
    as_of_date = Column(Date, nullable=False, comment="库龄截止日")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/CONFIRMED/LOCKED",
    )
    maker_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    fingerprint = Column(String(64), nullable=False, comment="底稿内容摘要")
    total_book_cost = Column(Numeric(14, 2), nullable=False, default=0)
    total_provision = Column(Numeric(14, 2), nullable=False, default=0)
    total_net = Column(Numeric(14, 2), nullable=False, default=0)
    line_count = Column(Integer, nullable=False, default=0)
    stale_count = Column(Integer, nullable=False, default=0)
    confirmed_at = Column(DateTime)
    note = Column(String(600), nullable=False, default="")


class InvAgingLine(Base, TimestampMixin):
    """底稿明细行：原值、库龄段、计提比例、跌价准备、净额。"""

    __tablename__ = "inv_aging_line"
    __table_args__ = (
        Index("ix_inv_aging_line_ws", "worksheet_id"),
        Index("ix_inv_aging_line_tenant", "tenant_id", "material_code"),
        {"comment": "存货跌价准备底稿明细"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    worksheet_id = Column(
        Integer, ForeignKey("inv_aging_worksheet.id"), nullable=False
    )
    material_id = Column(Integer)
    material_code = Column(String(50), nullable=False)
    material_name = Column(String(200), nullable=False)
    inventory_class = Column(String(32), nullable=False)
    location = Column(String(100), nullable=False, default="")
    batch_number = Column(String(100), nullable=False, default="")
    quantity = Column(Numeric(14, 4), nullable=False, default=0)
    unit_cost = Column(Numeric(12, 4), nullable=False, default=0)
    book_cost = Column(Numeric(14, 2), nullable=False, default=0)
    nrv = Column(Numeric(14, 2), comment="可变现净值")
    inbound_date = Column(Date)
    last_issue_date = Column(Date)
    aging_days = Column(Integer, nullable=False, default=0)
    aging_bucket = Column(String(16), nullable=False)
    rate = Column(Numeric(8, 4), nullable=False, default=0)
    method = Column(String(16), nullable=False, default="MAX")
    provision = Column(Numeric(14, 2), nullable=False, default=0)
    net_amount = Column(Numeric(14, 2), nullable=False, default=0)
    is_stale = Column(Boolean, nullable=False, default=False)
    stale_reason = Column(String(32), nullable=False, default="")
    disposal_advice = Column(String(32), nullable=False, default="")


class InvStaleItem(Base, TimestampMixin):
    """呆滞料识别与处置追踪。"""

    __tablename__ = "inv_stale_item"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "material_code",
            "location",
            "batch_number",
            "period",
            name="uq_inv_stale_item",
        ),
        Index("ix_inv_stale_tenant_status", "tenant_id", "status"),
        {"comment": "呆滞料清单与处置追踪"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    period = Column(String(7), nullable=False)
    worksheet_id = Column(Integer, ForeignKey("inv_aging_worksheet.id"))
    material_id = Column(Integer)
    material_code = Column(String(50), nullable=False)
    material_name = Column(String(200), nullable=False)
    inventory_class = Column(String(32), nullable=False)
    location = Column(String(100), nullable=False, default="")
    batch_number = Column(String(100), nullable=False, default="")
    quantity = Column(Numeric(14, 4), nullable=False, default=0)
    book_cost = Column(Numeric(14, 2), nullable=False, default=0)
    aging_days = Column(Integer, nullable=False, default=0)
    aging_bucket = Column(String(16), nullable=False)
    stale_reason = Column(
        String(32),
        nullable=False,
        comment="ECN_LEFTOVER/PROJECT_CANCELLED/OVER_PURCHASE/QUALITY_HOLD",
    )
    disposal_advice = Column(
        String(32),
        nullable=False,
        comment="TRANSFER_REUSE/RETURN_SUPPLIER/DISCOUNT_SALE/SCRAP",
    )
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/IN_PROGRESS/DONE/CANCELLED",
    )
    owner_id = Column(Integer, ForeignKey("users.id"))
    note = Column(String(600), nullable=False, default="")


class InvAgingAuditLog(Base, TimestampMixin):
    """底稿与政策变更审计日志。"""

    __tablename__ = "inv_aging_audit_log"
    __table_args__ = (
        Index("ix_inv_aging_audit_tenant", "tenant_id", "created_at"),
        UniqueConstraint("tenant_id", "request_id", name="uq_inv_aging_audit_req"),
        {"comment": "存货库龄跌价审计日志"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(32), nullable=False)
    target_type = Column(String(32), nullable=False, default="")
    target_id = Column(Integer)
    request_id = Column(String(36), nullable=False)
    digest = Column(String(64), nullable=False, default="")
    detail = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=False,
        default="",
    )


class InvStaleReuseReservation(Base, TimestampMixin):
    """呆滞料优先领用/复用预留与节支台账。"""

    __tablename__ = "inv_stale_reuse_reservation"
    __table_args__ = (
        Index("ix_inv_stale_reuse_tenant", "tenant_id", "status"),
        Index("ix_inv_stale_reuse_source", "tenant_id", "source_type", "source_id"),
        UniqueConstraint(
            "tenant_id", "request_id", name="uq_inv_stale_reuse_req"
        ),
        {"comment": "呆滞料复用预留与节支台账"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    reuse_no = Column(String(40), nullable=False, comment="复用单号")
    material_id = Column(Integer, nullable=False)
    material_code = Column(String(50), nullable=False)
    material_name = Column(String(200), nullable=False, default="")
    stock_id = Column(Integer, ForeignKey("material_stock.id"))
    location = Column(String(100), nullable=False, default="")
    batch_number = Column(String(100), nullable=False, default="")
    quantity = Column(Numeric(14, 4), nullable=False)
    unit_cost = Column(Numeric(12, 4), nullable=False, default=0)
    saved_amount = Column(Numeric(14, 2), nullable=False, default=0)
    aging_days = Column(Integer, nullable=False, default=0)
    aging_bucket = Column(String(16), nullable=False, default="")
    match_type = Column(
        String(16),
        nullable=False,
        default="EXACT",
        comment="EXACT/SPEC_ALT",
    )
    suggested_action = Column(
        String(24),
        nullable=False,
        default="PREFER_ISSUE",
        comment="PREFER_ISSUE/ALT_REUSE",
    )
    source_type = Column(
        String(32),
        nullable=False,
        comment="bom/purchase_request/purchase_order",
    )
    source_id = Column(Integer)
    source_ref = Column(String(80), nullable=False, default="")
    project_id = Column(Integer, ForeignKey("projects.id"))
    inventory_reservation_id = Column(
        Integer, ForeignKey("material_reservation.id")
    )
    status = Column(
        String(24),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE/CONSUMED/CANCELLED",
    )
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    request_id = Column(String(36), nullable=False)
    note = Column(String(600), nullable=False, default="")


class InvStaleSkipJustification(Base, TimestampMixin):
    """跳过呆滞料复用的结构化原因留痕（IPO 内控）。"""

    __tablename__ = "inv_stale_skip_justification"
    __table_args__ = (
        Index("ix_inv_stale_skip_tenant", "tenant_id", "created_at"),
        Index("ix_inv_stale_skip_source", "tenant_id", "source_type", "source_id"),
        UniqueConstraint(
            "tenant_id", "request_id", name="uq_inv_stale_skip_req"
        ),
        {"comment": "呆滞料跳过复用原因留痕"},
    )

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    material_id = Column(Integer)
    material_code = Column(String(50), nullable=False)
    material_name = Column(String(200), nullable=False, default="")
    candidate_stock_id = Column(Integer)
    candidate_qty = Column(Numeric(14, 4), nullable=False, default=0)
    candidate_saved_amount = Column(Numeric(14, 2), nullable=False, default=0)
    reason_code = Column(
        String(32),
        nullable=False,
        comment="SPEC_MISMATCH/WARRANTY/CUSTOMER_BRAND/QUALITY_RISK/OTHER",
    )
    reason_note = Column(String(600), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_id = Column(Integer)
    source_ref = Column(String(80), nullable=False, default="")
    project_id = Column(Integer, ForeignKey("projects.id"))
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    request_id = Column(String(36), nullable=False)
