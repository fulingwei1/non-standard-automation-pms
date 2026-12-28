"""车间领料/退料 ↔ 装配完工 ↔ 项目直接材料成本桥接模型。

设计对照 ERPNext Material Issue / Work Order Costing：
- 独立账本记录领退料与 BOM 限额，不改写既有 production/BOM 表
- 结转写入 ProjectCost，并用 CostOrigin(WMC:) 保证幂等
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Text,
    Date,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    Boolean,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from app.models.base import Base, TimestampMixin


class WmcBomQuota(Base, TimestampMixin):
    """项目/工单的计划 BOM 限额用量。"""

    __tablename__ = "wmc_bom_quotas"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    machine_id = Column(Integer, ForeignKey("machines.id"))
    material_id = Column(Integer, nullable=False, comment="物料ID（不强制 FK，避免跨模块耦合）")
    material_code = Column(String(64), nullable=False)
    material_name = Column(String(200), nullable=False, default="")
    planned_qty = Column(Numeric(14, 4), nullable=False, default=0)
    unit = Column(String(20), nullable=False, default="PCS")
    standard_unit_price = Column(Numeric(14, 4), nullable=False, default=0)
    bom_header_id = Column(Integer)
    bom_item_id = Column(Integer)
    loss_rate_limit = Column(Numeric(8, 4), nullable=False, default=0.05, comment="损耗红线")
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_id",
            "work_order_id",
            "material_id",
            name="uq_wmc_bom_quota",
        ),
        Index("ix_wmc_quota_project", "tenant_id", "project_id"),
        {"comment": "车间材料 BOM 限额"},
    )


class WmcIssue(Base, TimestampMixin):
    """车间领料单（对应 ERPNext Material Issue）。"""

    __tablename__ = "wmc_issues"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    doc_no = Column(String(40), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    machine_id = Column(Integer, ForeignKey("machines.id"))
    workshop_id = Column(Integer)
    status = Column(String(32), nullable=False, default="DRAFT")
    issue_date = Column(Date, nullable=False)
    applicant_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    remark = Column(String(500), nullable=False, default="")
    blocked_reason = Column(String(64), comment="OVER_ISSUE_BLOCKED 等")
    over_issue_id = Column(Integer, comment="关联超领审批单，避免循环 FK")

    __table_args__ = (
        UniqueConstraint("tenant_id", "doc_no", name="uq_wmc_issue_no"),
        Index("ix_wmc_issue_project", "tenant_id", "project_id", "status"),
        {"comment": "车间领料单"},
    )


class WmcIssueLine(Base, TimestampMixin):
    """领料明细行。"""

    __tablename__ = "wmc_issue_lines"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    issue_id = Column(Integer, ForeignKey("wmc_issues.id"), nullable=False)
    material_id = Column(Integer, nullable=False)
    material_code = Column(String(64), nullable=False)
    material_name = Column(String(200), nullable=False, default="")
    qty = Column(Numeric(14, 4), nullable=False)
    unit = Column(String(20), nullable=False, default="PCS")
    unit_price = Column(Numeric(14, 4), nullable=False, default=0, comment="移动加权/批次单价")
    amount = Column(Numeric(14, 2), nullable=False, default=0)
    batch_no = Column(String(64), nullable=False, default="")
    valuation_method = Column(String(24), nullable=False, default="MOVING_AVG")

    __table_args__ = (
        Index("ix_wmc_issue_line", "tenant_id", "issue_id"),
        {"comment": "车间领料明细"},
    )


class WmcReturn(Base, TimestampMixin):
    """余料退库单（冲减材料成本）。"""

    __tablename__ = "wmc_returns"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    doc_no = Column(String(40), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    machine_id = Column(Integer, ForeignKey("machines.id"))
    status = Column(String(32), nullable=False, default="DRAFT")
    return_date = Column(Date, nullable=False)
    applicant_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    remark = Column(String(500), nullable=False, default="")

    __table_args__ = (
        UniqueConstraint("tenant_id", "doc_no", name="uq_wmc_return_no"),
        Index("ix_wmc_return_project", "tenant_id", "project_id", "status"),
        {"comment": "车间退料单"},
    )


class WmcReturnLine(Base, TimestampMixin):
    """退料明细行。"""

    __tablename__ = "wmc_return_lines"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    return_id = Column(Integer, ForeignKey("wmc_returns.id"), nullable=False)
    material_id = Column(Integer, nullable=False)
    material_code = Column(String(64), nullable=False)
    material_name = Column(String(200), nullable=False, default="")
    qty = Column(Numeric(14, 4), nullable=False)
    unit = Column(String(20), nullable=False, default="PCS")
    unit_price = Column(Numeric(14, 4), nullable=False, default=0)
    amount = Column(Numeric(14, 2), nullable=False, default=0)
    batch_no = Column(String(64), nullable=False, default="")
    source_issue_line_id = Column(Integer, ForeignKey("wmc_issue_lines.id"))

    __table_args__ = (
        Index("ix_wmc_return_line", "tenant_id", "return_id"),
        {"comment": "车间退料明细"},
    )


class WmcOverIssue(Base, TimestampMixin):
    """超 BOM 领料审批单。"""

    __tablename__ = "wmc_over_issues"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    doc_no = Column(String(40), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    issue_id = Column(Integer, ForeignKey("wmc_issues.id"))
    material_id = Column(Integer, nullable=False)
    material_code = Column(String(64), nullable=False)
    planned_qty = Column(Numeric(14, 4), nullable=False)
    net_qty_before = Column(Numeric(14, 4), nullable=False)
    request_qty = Column(Numeric(14, 4), nullable=False)
    over_qty = Column(Numeric(14, 4), nullable=False)
    reason_code = Column(String(32), nullable=False, comment="DESIGN_CHANGE/ASSEMBLY_DAMAGE/...")
    reason_note = Column(String(600), nullable=False, default="")
    status = Column(String(24), nullable=False, default="PENDING")
    applicant_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    reviewed_at = Column(DateTime)
    review_note = Column(String(600), nullable=False, default="")

    __table_args__ = (
        UniqueConstraint("tenant_id", "doc_no", name="uq_wmc_over_issue_no"),
        Index("ix_wmc_over_status", "tenant_id", "status"),
        {"comment": "超领审批单"},
    )


class WmcCostPosting(Base, TimestampMixin):
    """装配完工直接材料成本结转（幂等可追溯）。"""

    __tablename__ = "wmc_cost_postings"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    posting_no = Column(String(40), nullable=False)
    origin_key = Column(String(96), nullable=False, comment="幂等键 WMC:WO:id 或 WMC:MONTH:yyyy-mm:project")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    machine_id = Column(Integer, ForeignKey("machines.id"))
    period = Column(String(7), comment="按月结转 yyyy-mm")
    kind = Column(String(16), nullable=False, default="POST", comment="POST/REVERSE")
    status = Column(String(24), nullable=False, default="POSTED")
    amount = Column(Numeric(14, 2), nullable=False, default=0)
    cost_date = Column(Date, nullable=False)
    project_cost_id = Column(Integer, ForeignKey("project_costs.id"))
    original_id = Column(Integer, ForeignKey("wmc_cost_postings.id"))
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    fingerprint = Column(String(64), nullable=False, default="")
    note = Column(String(600), nullable=False, default="")
    snapshot = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=False,
        default="{}",
        comment="领退料溯源快照 JSON",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "posting_no", name="uq_wmc_posting_no"),
        UniqueConstraint("tenant_id", "origin_key", "kind", name="uq_wmc_posting_origin"),
        Index("ix_wmc_posting_project", "tenant_id", "project_id", "status"),
        {"comment": "车间材料成本结转"},
    )


class WmcCostTrace(Base, TimestampMixin):
    """结转分录与领退料行的溯源关联。"""

    __tablename__ = "wmc_cost_traces"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    posting_id = Column(Integer, ForeignKey("wmc_cost_postings.id"), nullable=False)
    source_type = Column(String(16), nullable=False, comment="ISSUE/RETURN")
    source_doc_id = Column(Integer, nullable=False)
    source_line_id = Column(Integer, nullable=False)
    material_id = Column(Integer, nullable=False)
    qty = Column(Numeric(14, 4), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)

    __table_args__ = (
        Index("ix_wmc_trace_posting", "tenant_id", "posting_id"),
        UniqueConstraint(
            "tenant_id",
            "posting_id",
            "source_type",
            "source_line_id",
            name="uq_wmc_trace_line",
        ),
        {"comment": "材料成本溯源"},
    )


class WmcAuditEvent(Base, TimestampMixin):
    """桥接模块审计事件。"""

    __tablename__ = "wmc_audit_events"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(40), nullable=False)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=False)
    request_key = Column(String(64), nullable=False, default="")
    detail = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=False, default="")

    __table_args__ = (
        Index("ix_wmc_audit_entity", "tenant_id", "entity_type", "entity_id"),
        UniqueConstraint("tenant_id", "request_key", name="uq_wmc_audit_request"),
        {"comment": "车间材料成本桥接审计"},
    )
