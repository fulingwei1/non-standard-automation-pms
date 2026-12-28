"""售前贯通记录。原业务系统仍持有商机、报价、审批、合同、项目和实际成本。"""

from sqlalchemy import (
    JSON,
    Column,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import deferred
from app.models.base import Base, TimestampMixin


class PresaleFlow(Base, TimestampMixin):
    __tablename__ = "presale_flows"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    ticket_id = Column(
        Integer, ForeignKey("presale_support_ticket.id"), nullable=False, unique=True
    )
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    revision = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="NEW")
    analysis_id = Column(Integer, ForeignKey("presale_ai_requirement_analysis.id"))
    solution_id = Column(Integer, ForeignKey("presale_solution.id"))
    cost_draft_id = Column(Integer, ForeignKey("presale_ai_quotation.id"))
    quote_id = Column(Integer, ForeignKey("quotes.id"), unique=True)
    quote_version_id = Column(Integer, ForeignKey("quote_versions.id"))
    quote_approval_id = Column(Integer, ForeignKey("approval_instances.id"))
    contract_id = Column(Integer, ForeignKey("contracts.id"), unique=True)
    contract_approval_id = Column(Integer, ForeignKey("approval_instances.id"))
    project_id = Column(Integer, ForeignKey("projects.id"), unique=True)
    case_id = Column(Integer, ForeignKey("presale_knowledge_case.id"), unique=True)
    # 引用的来源在附件表；保存确认值、选用模块、风险处置和核价快照。
    data = Column(JSON, nullable=False, default=dict)
    __table_args__ = (
        Index("idx_presale_flow_inbox", "tenant_id", "status", "owner_id"),
    )


class PresaleSource(Base, TimestampMixin):
    __tablename__ = "presale_flow_sources"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    flow_id = Column(Integer, ForeignKey("presale_flows.id"), nullable=False)
    revision = Column(Integer, nullable=False)
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)
    kind = Column(String(24), nullable=False)
    size = Column(Integer, nullable=False)
    # 不发布到静态目录。仅在检查原工单权限后加载文件内容。
    content = deferred(
        Column(
            LargeBinary().with_variant(MEDIUMBLOB(), "mysql", "mariadb"), nullable=False
        )
    )
    parsed = deferred(Column(JSON, nullable=False))
    __table_args__ = (
        Index("idx_presale_sources_flow", "tenant_id", "flow_id", "revision"),
    )


class PresaleEvent(Base, TimestampMixin):
    __tablename__ = "presale_flow_events"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    flow_id = Column(Integer, ForeignKey("presale_flows.id"), nullable=False)
    revision = Column(Integer, nullable=False)
    request_key = Column(String(36), nullable=False)
    request_digest = Column(String(64), nullable=False)
    action = Column(String(40), nullable=False)
    status = Column(String(32), nullable=False)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    operator_name = Column(String(100), nullable=False)
    comment = Column(Text)
    snapshot = deferred(Column(JSON, nullable=False))
    __table_args__ = (
        UniqueConstraint("flow_id", "revision", name="uq_presale_flow_revision"),
        UniqueConstraint("flow_id", "request_key", name="uq_presale_flow_action"),
        Index("idx_presale_events_flow", "tenant_id", "flow_id"),
    )
