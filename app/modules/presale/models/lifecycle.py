"""售前贯通记录。原业务系统仍持有商机、报价、审批、合同、项目和实际成本。"""

from sqlalchemy import (
    JSON,
    Boolean,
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
    # 最终中标/签约档位（basic/standard/premium）；空表示沿用旧单档 estimate。
    selected_tier = Column(String(32), nullable=True, comment="选定签约档位编码")
    # 引用的来源在附件表；保存确认值、选用模块、风险处置和核价快照。
    data = Column(JSON, nullable=False, default=dict)
    __table_args__ = (
        Index("idx_presale_flow_inbox", "tenant_id", "status", "owner_id"),
    )


class PresaleFlowConfigTier(Base, TimestampMixin):
    """同工单多档配置方案（降本/标配/高配）独立核价快照。"""

    __tablename__ = "presale_flow_config_tiers"
    id = Column(Integer, primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    flow_id = Column(Integer, ForeignKey("presale_flows.id"), nullable=False)
    tier_code = Column(String(32), nullable=False, comment="档位编码 basic/standard/premium")
    tier_label = Column(String(50), nullable=False, comment="档位展示名，如降本版")
    sort_order = Column(Integer, nullable=False, default=0, comment="并排排序")
    is_primary = Column(Boolean, nullable=False, default=False, comment="主档（克隆源）")
    is_selected = Column(Boolean, nullable=False, default=False, comment="最终签约档")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    cost_draft_id = Column(Integer, ForeignKey("presale_ai_quotation.id"))
    lead_days = Column(Integer, comment="预计交期天数")
    highlights = Column(Text, comment="客户版核心亮点")
    config_diff = Column(Text, comment="相对主档的配置差异说明")
    cloned_from = Column(String(32), comment="派生自哪一档")
    # 与 flow.data.estimate 同构的完整核价快照（含成本，内部评审用）
    estimate = Column(JSON, nullable=False, default=dict)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "flow_id", "tier_code", name="uq_presale_flow_config_tier"
        ),
        Index("idx_presale_flow_config_tiers", "tenant_id", "flow_id", "is_active"),
        {"comment": "售前多档配置方案核价"},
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
