# -*- coding: utf-8 -*-
"""ECN 落地执行核销清单（改图→改单→换料→质检）。"""

from sqlalchemy import (
    JSON,
    Boolean,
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

# 四阶段核销
PHASE_DRAWING_CHANGE = "DRAWING_CHANGE"
PHASE_ORDER_CHANGE = "ORDER_CHANGE"
PHASE_MATERIAL_CHANGE = "MATERIAL_CHANGE"
PHASE_QC = "QC"

CHECKLIST_PHASES = (
    (PHASE_DRAWING_CHANGE, "改图", 1),
    (PHASE_ORDER_CHANGE, "改单", 2),
    (PHASE_MATERIAL_CHANGE, "换料", 3),
    (PHASE_QC, "质检", 4),
)

ITEM_PENDING = "PENDING"
ITEM_DONE = "DONE"
ITEM_SKIPPED = "SKIPPED"


class EcnExecutionChecklistItem(Base, TimestampMixin):
    """ECN 落地执行核销检查项。

    兼容老 ECN：无核销清单时不强制拦截既有流转；
    一旦初始化核销清单，未全部核销前给出明确状态与提示。
    """

    __tablename__ = "ecn_execution_checklist_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    ecn_id = Column(Integer, ForeignKey("ecn.id"), nullable=False, comment="ECN ID")

    phase = Column(
        String(30),
        nullable=False,
        comment="核销阶段: DRAWING_CHANGE/ORDER_CHANGE/MATERIAL_CHANGE/QC",
    )
    phase_name = Column(String(50), comment="阶段名称")
    phase_order = Column(Integer, default=0, comment="阶段顺序")
    title = Column(String(200), nullable=False, comment="检查项标题")

    is_checked = Column(Boolean, default=False, comment="是否已勾选核销")
    status = Column(
        String(20),
        default=ITEM_PENDING,
        comment="状态: PENDING/DONE/SKIPPED",
    )
    executor_id = Column(Integer, ForeignKey("users.id"), comment="执行人")
    executor_name = Column(String(100), comment="执行人姓名")
    completed_at = Column(DateTime, comment="完成时间")
    checked_by = Column(Integer, ForeignKey("users.id"), comment="勾选人")
    checked_at = Column(DateTime, comment="勾选时间")

    evidence_note = Column(Text, comment="凭证备注")
    evidence_refs = Column(JSON, comment="关联凭证/附件引用(JSON)")

    remark = Column(Text, comment="备注")

    ecn = relationship("Ecn")
    executor = relationship("User", foreign_keys=[executor_id])
    checker = relationship("User", foreign_keys=[checked_by])

    __table_args__ = (
        Index("idx_ecn_checklist_ecn", "ecn_id"),
        Index("idx_ecn_checklist_phase", "phase"),
        Index("idx_ecn_checklist_status", "status"),
        Index("idx_ecn_checklist_tenant", "tenant_id"),
        {"comment": "ECN落地执行核销清单"},
    )

    def __repr__(self):
        return f"<EcnExecutionChecklistItem ecn={self.ecn_id} phase={self.phase}>"
