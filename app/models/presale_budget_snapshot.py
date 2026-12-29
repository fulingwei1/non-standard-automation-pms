# -*- coding: utf-8 -*-
"""售前估算分项预算基线快照：交接时冻结，后续不可篡改金额。"""

from sqlalchemy import (
    Column,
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


class ProjectPresaleBudgetSnapshot(Base, TimestampMixin):
    """售前估算成本基线快照头（冻结后只读）。"""

    __tablename__ = "project_presale_budget_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    snapshot_no = Column(String(40), nullable=False, comment="快照编号")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    quote_id = Column(Integer, comment="来源报价单ID")
    quote_version_id = Column(Integer, comment="来源报价版本ID")
    flow_id = Column(Integer, comment="售前流程ID")
    ticket_id = Column(Integer, comment="售前工单ID")
    total_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="售前估算总额"
    )
    status = Column(
        String(20),
        nullable=False,
        default="FROZEN",
        comment="FROZEN（仅允许冻结态）",
    )
    source_digest = Column(String(64), comment="核价内容摘要哈希")
    frozen_by = Column(
        Integer, ForeignKey("users.id"), nullable=False, comment="冻结人"
    )
    frozen_at = Column(DateTime, nullable=False, comment="冻结时间")
    remark = Column(Text, comment="备注")

    items = relationship(
        "ProjectPresaleBudgetSnapshotItem",
        back_populates="snapshot",
        cascade="all, delete-orphan",
        order_by="ProjectPresaleBudgetSnapshotItem.item_no",
    )
    project = relationship("Project")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "snapshot_no", name="uq_presale_budget_snap_no"
        ),
        UniqueConstraint(
            "tenant_id", "project_id", name="uq_presale_budget_snap_project"
        ),
        Index("ix_presale_budget_snap_tenant", "tenant_id", "project_id"),
        Index("ix_presale_budget_snap_quote", "tenant_id", "quote_id"),
        {"comment": "售前估算分项预算基线快照"},
    )


class ProjectPresaleBudgetSnapshotItem(Base, TimestampMixin):
    """售前估算按成本类别快照明细（冻结后只读）。"""

    __tablename__ = "project_presale_budget_snapshot_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    snapshot_id = Column(
        Integer,
        ForeignKey("project_presale_budget_snapshots.id"),
        nullable=False,
        comment="快照ID",
    )
    item_no = Column(Integer, nullable=False, comment="行号")
    cost_category = Column(String(50), nullable=False, comment="成本类别")
    cost_item = Column(String(200), nullable=False, comment="成本项名称")
    description = Column(Text, comment="说明")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="售前估算金额")
    source_kind = Column(String(20), comment="来源种类 material/labor/service")
    source_quote_id = Column(Integer, comment="来源报价单ID")
    remark = Column(Text, comment="备注")

    snapshot = relationship("ProjectPresaleBudgetSnapshot", back_populates="items")

    __table_args__ = (
        UniqueConstraint(
            "snapshot_id", "item_no", name="uq_presale_budget_snap_item_no"
        ),
        UniqueConstraint(
            "snapshot_id",
            "cost_category",
            name="uq_presale_budget_snap_item_cat",
        ),
        Index("ix_presale_budget_snap_item_cat", "snapshot_id", "cost_category"),
        {"comment": "售前估算分项预算快照明细"},
    )
