"""人工核算的月结版本、排他来源及审计记录。人员金额只保存在受保护的版本内。"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Text,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from app.models.base import Base, TimestampMixin


class PayrollPeriod(Base, TimestampMixin):
    __tablename__ = "labor_periods"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    period = Column(String(7), nullable=False, comment="工资所属月")
    revision = Column(Integer, nullable=False, default=0, comment="并发版本")
    current_id = Column(Integer, comment="当前批次")
    status = Column(String(24), nullable=False, default="OPEN")
    __table_args__ = (UniqueConstraint("tenant_id", "period", name="uq_labor_month"),)


class PayrollRun(Base, TimestampMixin):
    __tablename__ = "labor_runs"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    period_id = Column(Integer, ForeignKey("labor_periods.id"), nullable=False)
    version = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, default="DRAFT")
    maker_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    approval_id = Column(Integer, ForeignKey("approval_instances.id"))
    source = Column(String(24), nullable=False)
    fingerprint = Column(
        String(64), nullable=False, comment="原始输入、人员映射及已核工时摘要"
    )
    data = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=False,
        comment="薪酬与核对快照密文",
    )
    closed_at = Column(DateTime)
    __table_args__ = (
        UniqueConstraint("period_id", "version", name="uq_labor_version"),
    )


class PayrollEvent(Base, TimestampMixin):
    __tablename__ = "labor_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    period_id = Column(Integer, ForeignKey("labor_periods.id"), nullable=False)
    run_id = Column(Integer, ForeignKey("labor_runs.id"), nullable=False)
    revision = Column(Integer, nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(24), nullable=False)
    request_id = Column(String(36), nullable=False)
    digest = Column(String(64), nullable=False)
    note = Column(String(600), nullable=False, default="")
    __table_args__ = (
        UniqueConstraint("period_id", "revision", name="uq_labor_event"),
        UniqueConstraint("tenant_id", "request_id", name="uq_labor_request"),
    )


class CostPosting(Base, TimestampMixin):
    """月结项目/研发/其他成本或冲销分录。明细行不对项目成员披露人员金额。"""

    __tablename__ = "labor_postings"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    run_id = Column(Integer, ForeignKey("labor_runs.id"), nullable=False)
    destination = Column(String(80), nullable=False)
    kind = Column(String(16), nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    project_cost_id = Column(Integer, ForeignKey("project_costs.id"))
    rd_cost_id = Column(Integer, ForeignKey("rd_cost.id"))
    original_id = Column(Integer, ForeignKey("labor_postings.id"))
    __table_args__ = (
        UniqueConstraint("run_id", "destination", "kind", name="uq_labor_posting"),
    )


class CostOrigin(Base, TimestampMixin):
    """不改写历史业务表。新归集使用唯一来源键，由调用方在同一事务维护。"""

    __tablename__ = "cost_origins"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    origin = Column(String(96), nullable=False, comment="来源类型及原单标识")
    fingerprint = Column(String(64), nullable=False)
    actor_id = Column(Integer)
    record_id = Column(Integer)
    __table_args__ = (
        UniqueConstraint("tenant_id", "origin", name="uq_cost_origin"),
        Index("ix_cost_origin_record", "tenant_id", "record_id"),
    )


class PayrollAccess(Base):
    """仅记录访问人、期间及用途，不复制薪酬内容。"""

    __tablename__ = "labor_access"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    period = Column(String(7), nullable=False)
    run_id = Column(Integer, ForeignKey("labor_runs.id"))
    purpose = Column(String(24), nullable=False)
    accessed_at = Column(DateTime, nullable=False)
    __table_args__ = (
        Index("ix_labor_access_month", "tenant_id", "period", "accessed_at"),
    )


class LaborTimeLink(Base, TimestampMixin):
    """工时原单的可选机台、生产工单及起止时段。一张工时单最多一条。"""

    __tablename__ = "labor_time_links"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    timesheet_id = Column(
        Integer,
        ForeignKey("timesheet.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    machine_id = Column(Integer, ForeignKey("machines.id"))
    work_order_id = Column(Integer, ForeignKey("work_order.id"))
    start_at = Column(String(5))
    end_at = Column(String(5))
    reference = Column(String(100))
    __table_args__ = (Index("ix_labor_order", "tenant_id", "work_order_id"),)


class CostDocument(Base, TimestampMixin):
    """共享费用、差异报告、规则与措施。登记与项目实际发生分开保留。"""

    __tablename__ = "cost_documents"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"))
    kind = Column(String(28), nullable=False)
    reference = Column(String(96), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    data = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=False)
    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "reference", name="uq_cost_document"),
        Index("ix_cost_document_scope", "tenant_id", "kind", "project_id"),
    )
