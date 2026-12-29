# -*- coding: utf-8 -*-
"""跨项目多专业工程师产能负荷与防冲突排程闭环模型。

复用既有 EngineerCapacity / EngineerTaskAssignment 作为能力与任务源，
本模块补齐：专业画像、周可用工时扣减、周计划投入、冲突记录、借调/外包申请。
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


class CapacityDisciplineProfile(Base, TimestampMixin):
    """工程师专业画像（非标六大专业）。"""

    __tablename__ = "ecl_discipline_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "engineer_id", name="uq_ecl_discipline_engineer"),
        Index("idx_ecl_disc_tenant_dept", "tenant_id", "department_id"),
        Index("idx_ecl_disc_tenant_primary", "tenant_id", "primary_discipline"),
        {"comment": "工程师产能-专业画像"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    engineer_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="工程师ID")
    department_id = Column(Integer, nullable=True, comment="部门ID")
    primary_discipline = Column(
        String(32),
        nullable=False,
        comment="MECHANICAL/ELECTRICAL/SOFTWARE_PLC/VISION/ASSEMBLY/COMMISSIONING",
    )
    secondary_disciplines = Column(Text, nullable=True, comment="次专业 JSON 数组")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    remark = Column(Text, nullable=True)

    engineer = relationship("User", foreign_keys=[engineer_id])


class CapacityWeeklyAvailability(Base, TimestampMixin):
    """工程师周可用工时（默认 40h，支持请假/非项目占用扣减）。"""

    __tablename__ = "ecl_weekly_availability"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "engineer_id",
            "week_start",
            name="uq_ecl_avail_engineer_week",
        ),
        Index("idx_ecl_avail_tenant_week", "tenant_id", "week_start"),
        {"comment": "工程师产能-周可用工时"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    engineer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    week_start = Column(Date, nullable=False, comment="周一起始日")
    base_hours = Column(Numeric(8, 2), nullable=False, default=40, comment="基准周工时")
    leave_hours = Column(Numeric(8, 2), nullable=False, default=0, comment="请假扣减工时")
    non_project_hours = Column(
        Numeric(8, 2), nullable=False, default=0, comment="非项目占用扣减工时"
    )
    available_hours = Column(Numeric(8, 2), nullable=False, default=40, comment="净可用工时")
    remark = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    engineer = relationship("User", foreign_keys=[engineer_id])


class CapacityWeekAllocation(Base, TimestampMixin):
    """工程师跨项目周计划投入（热力图数据源，审批回写目标表）。"""

    __tablename__ = "ecl_week_allocations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "engineer_id",
            "project_id",
            "discipline",
            "week_start",
            "source",
            "source_ref_id",
            name="uq_ecl_alloc_key",
        ),
        Index("idx_ecl_alloc_tenant_week", "tenant_id", "week_start"),
        Index("idx_ecl_alloc_tenant_eng_week", "tenant_id", "engineer_id", "week_start"),
        Index("idx_ecl_alloc_tenant_project", "tenant_id", "project_id"),
        Index("idx_ecl_alloc_tenant_disc", "tenant_id", "discipline"),
        {"comment": "工程师产能-周计划投入"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    engineer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    discipline = Column(String(32), nullable=False, comment="专业编码")
    week_start = Column(Date, nullable=False, comment="周一起始日")
    planned_hours = Column(Numeric(8, 2), nullable=False, default=0, comment="计划投入工时")
    source = Column(
        String(32),
        nullable=False,
        default="MANUAL",
        comment="ASSIGNMENT/STAFFING/MANUAL/OUTSOURCE_COVER",
    )
    source_ref_id = Column(
        Integer, nullable=False, default=0, comment="来源单据/任务ID，手工分配为 0"
    )
    is_field_trip = Column(
        Boolean, nullable=False, default=False, comment="是否现场调试/出差档期"
    )
    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE/RELEASED/CANCELLED",
    )
    remark = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    engineer = relationship("User", foreign_keys=[engineer_id])
    project = relationship("Project", foreign_keys=[project_id])


class CapacityConflictRecord(Base, TimestampMixin):
    """档期冲突/超负荷冲突明细。"""

    __tablename__ = "ecl_conflict_records"
    __table_args__ = (
        Index("idx_ecl_conflict_tenant_status", "tenant_id", "status"),
        Index("idx_ecl_conflict_tenant_eng", "tenant_id", "engineer_id"),
        Index("idx_ecl_conflict_tenant_week", "tenant_id", "week_start"),
        {"comment": "工程师产能-冲突记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    conflict_no = Column(String(50), nullable=False, comment="冲突单号")
    conflict_type = Column(
        String(32),
        nullable=False,
        comment="SCHEDULE_OVERLAP/WEEKLY_OVERLOAD",
    )
    engineer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    discipline = Column(String(32), nullable=True)
    week_start = Column(Date, nullable=True)
    overlap_start = Column(Date, nullable=True)
    overlap_end = Column(Date, nullable=True)
    excess_hours = Column(Numeric(8, 2), nullable=False, default=0)
    project_ids = Column(Text, nullable=True, comment="涉及项目ID JSON")
    detail_json = Column(Text, nullable=True, comment="冲突明细 JSON")
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="OPEN/MITIGATED/RESOLVED/IGNORED",
    )
    staffing_request_id = Column(Integer, nullable=True, comment="关联借调/外包申请ID")

    engineer = relationship("User", foreign_keys=[engineer_id])


class CapacityStaffingRequest(Base, TimestampMixin):
    """资源借调 / 外部技术外包补位申请。"""

    __tablename__ = "ecl_staffing_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_no", name="uq_ecl_staffing_no"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_ecl_staffing_idem"),
        Index("idx_ecl_staffing_tenant_status", "tenant_id", "status"),
        Index("idx_ecl_staffing_tenant_type", "tenant_id", "request_type"),
        {"comment": "工程师产能-借调/外包申请"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    request_no = Column(String(50), nullable=False)
    idempotency_key = Column(String(64), nullable=False)
    request_type = Column(
        String(32),
        nullable=False,
        comment="INTERNAL_TRANSFER/EXTERNAL_OUTSOURCE",
    )
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/PENDING/APPROVED/REJECTED/EXECUTED/CANCELLED",
    )
    engineer_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="借调工程师")
    discipline = Column(String(32), nullable=False)
    from_project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    to_project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    from_department_id = Column(Integer, nullable=True)
    to_department_id = Column(Integer, nullable=True)
    week_start = Column(Date, nullable=False)
    week_end = Column(Date, nullable=False)
    hours_per_week = Column(Numeric(8, 2), nullable=False, default=0)
    is_field_trip = Column(Boolean, nullable=False, default=False)
    estimated_cost = Column(
        Numeric(14, 2), nullable=True, comment="外包预计费用"
    )
    vendor_name = Column(String(200), nullable=True, comment="外包供应商/团队")
    reason = Column(Text, nullable=False)
    conflict_id = Column(Integer, nullable=True, comment="关联冲突ID")
    approver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_note = Column(Text, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    executed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    remark = Column(Text, nullable=True)

    engineer = relationship("User", foreign_keys=[engineer_id])
    from_project = relationship("Project", foreign_keys=[from_project_id])
    to_project = relationship("Project", foreign_keys=[to_project_id])


class CapacityStaffingAudit(Base, TimestampMixin):
    """借调/外包申请审计日志。"""

    __tablename__ = "ecl_staffing_audits"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "action",
            "request_id",
            "request_token",
            name="uq_ecl_staffing_audit_idem",
        ),
        Index("idx_ecl_staffing_audit_req", "tenant_id", "request_id"),
        {"comment": "工程师产能-借调/外包审计"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    action = Column(String(40), nullable=False)
    request_id = Column(Integer, nullable=False)
    request_token = Column(String(64), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    detail = Column(Text, nullable=True)
