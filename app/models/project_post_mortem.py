# -*- coding: utf-8 -*-
"""项目终验复盘（Post-Mortem）记录。"""

from sqlalchemy import (
    Boolean,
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


class ProjectPostMortem(Base, TimestampMixin):
    """终验后项目复盘报告：毛利瀑布快照 + 归因 + 经验教训。"""

    __tablename__ = "project_post_mortems"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    report_no = Column(String(40), nullable=False, comment="复盘报告编号")
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/IN_REVIEW/APPROVED",
    )

    # 毛利快照
    contracted_margin_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="签约基准毛利"
    )
    contracted_margin_rate = Column(
        Numeric(8, 4), nullable=False, default=0, comment="签约毛利率(%)"
    )
    actual_margin_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="实际终验毛利"
    )
    actual_margin_rate = Column(
        Numeric(8, 4), nullable=False, default=0, comment="实际毛利率(%)"
    )
    margin_erosion_amount = Column(
        Numeric(14, 2), nullable=False, default=0, comment="毛利滑坡金额"
    )
    after_sales_expense = Column(
        Numeric(14, 2),
        nullable=False,
        default=0,
        comment="终验后售后期间费用(不进COGS)",
    )
    module_reuse_rate = Column(
        Numeric(8, 4), nullable=True, comment="模块复用率(%)"
    )

    waterfall_snapshot_json = Column(Text, comment="毛利瀑布完整快照 JSON")
    top_overrun_items_json = Column(Text, comment="Top5 成本超支项 JSON")
    top_delay_reasons_json = Column(Text, comment="Top3 延期原因 JSON")
    leak_attribution_json = Column(Text, comment="五大漏损归因 JSON")

    lessons_learned = Column(Text, comment="经验教训")
    improvement_actions = Column(Text, comment="改进动作")
    feed_back_to_presale = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="是否反哺售前报价参考",
    )
    allocation_scheme = Column(
        String(40),
        comment="生成时使用的三费分摊口径",
    )

    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="更新人")
    reviewed_by = Column(Integer, ForeignKey("users.id"), comment="评审人")
    reviewed_at = Column(DateTime, comment="评审定稿时间")
    remark = Column(String(500), comment="备注")

    project = relationship("Project")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "report_no", name="uq_project_post_mortem_report_no"
        ),
        Index("ix_project_post_mortem_tenant_project", "tenant_id", "project_id"),
        Index("ix_project_post_mortem_status", "tenant_id", "status"),
        {"comment": "项目终验复盘报告"},
    )
