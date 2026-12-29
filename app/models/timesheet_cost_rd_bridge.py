# -*- coding: utf-8 -*-
"""工时审批 ↔ 项目人工成本 ↔ 研发费用归集联动模型。"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from .base import Base, TimestampMixin


class LaborBurdenRate(Base, TimestampMixin):
    """标准人工费率（含社保公积金分摊系数），按人员/岗位/职级生效期维护。"""

    __tablename__ = "labor_burden_rates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    scope_type = Column(
        String(20),
        nullable=False,
        comment="USER/POSITION/JOB_LEVEL/DEFAULT",
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    job_level_id = Column(Integer, ForeignKey("job_levels.id"), nullable=True)
    base_hourly_rate = Column(Numeric(14, 2), nullable=False, comment="基本时薪")
    burden_factor = Column(
        Numeric(8, 4),
        nullable=False,
        default=1,
        comment="社保公积金分摊系数，如1.4000",
    )
    effective_from = Column(Date, nullable=False, comment="生效日")
    effective_to = Column(Date, nullable=True, comment="失效日（空=长期）")
    is_active = Column(Boolean, nullable=False, default=True)
    remark = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        Index("ix_lbr_tenant_scope", "tenant_id", "scope_type"),
        Index("ix_lbr_tenant_user", "tenant_id", "user_id"),
        Index("ix_lbr_tenant_position", "tenant_id", "position_id"),
        Index("ix_lbr_tenant_level", "tenant_id", "job_level_id"),
        Index("ix_lbr_effective", "tenant_id", "effective_from", "effective_to"),
        {"comment": "标准人工费率（含负担系数）"},
    )


class TimesheetCostLedger(Base, TimestampMixin):
    """工时入账/红字冲销台账，按来源工时单幂等，保留 IPO 审计轨迹。"""

    __tablename__ = "timesheet_cost_ledger"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    timesheet_id = Column(Integer, ForeignKey("timesheet.id"), nullable=False)
    generation = Column(Integer, nullable=False, default=1, comment="同一工时重入账代数")
    entry_kind = Column(String(16), nullable=False, comment="POST/REVERSE")
    destination = Column(String(16), nullable=False, comment="PROJECT/RD")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    rd_project_id = Column(Integer, ForeignKey("rd_project.id"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    work_date = Column(Date, nullable=False)
    hours = Column(Numeric(5, 2), nullable=False)
    overtime_type = Column(String(20), nullable=False, default="NORMAL")
    base_hourly_rate = Column(Numeric(14, 2), nullable=False)
    burden_factor = Column(Numeric(8, 4), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False, comment="正数入账/负数冲销")
    rate_source = Column(String(40), nullable=True)
    project_cost_id = Column(Integer, ForeignKey("project_costs.id"), nullable=True)
    rd_cost_id = Column(Integer, ForeignKey("rd_cost.id"), nullable=True)
    reverses_entry_id = Column(
        Integer, ForeignKey("timesheet_cost_ledger.id"), nullable=True
    )
    status = Column(String(20), nullable=False, default="ACTIVE", comment="ACTIVE/REVERSED")
    fingerprint = Column(String(64), nullable=False)
    remark = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "timesheet_id",
            "entry_kind",
            "generation",
            name="uq_tcrb_ledger_idempotent",
        ),
        Index("ix_tcl_tenant_date", "tenant_id", "work_date"),
        Index("ix_tcl_tenant_ts", "tenant_id", "timesheet_id"),
        Index("ix_tcl_tenant_user_date", "tenant_id", "user_id", "work_date"),
        Index("ix_tcl_tenant_status", "tenant_id", "status"),
        {"comment": "工时成本联动台账"},
    )
