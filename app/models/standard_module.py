# -*- coding: utf-8 -*-
"""标准模块库：可复用工程模块、版本、BOM/AVL、用法与问题闭环。"""

from sqlalchemy import (
    JSON,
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

MODULE_CATEGORIES = ["机械", "电气", "视觉", "PLC", "上位机", "测试"]
CATEGORY_ALIASES = {"结构": "机械", "软件": "上位机"}
VERSION_STATUSES = ["DRAFT", "REVIEWED", "RECOMMENDED", "DEPRECATED"]

CANDIDATE_STATUSES = ["PENDING", "ADOPTED", "REJECTED"]
ISSUE_SOURCE_TYPES = ["ECN", "FIELD_ISSUE"]

REUSE_MODES = ["FULL_REUSE", "PARAM_TWEAK", "CUSTOM_NEW"]
PUBLISHED_VERSION_STATUS = "RECOMMENDED"  # 产品口径 PUBLISHED
DEFAULT_REUSE_THRESHOLD_PCT = 40.0
OVERRIDE_STATUSES = ["DRAFT", "PENDING", "APPROVED", "REJECTED", "WITHDRAWN"]
BASELINE_STATUSES = ["ACTIVE", "SUPERSEDED"]


class AiStandardModule(Base, TimestampMixin):
    """标准模块主数据（映射既有 ai_standard_modules 表）。"""

    __tablename__ = "ai_standard_modules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_name = Column(String(100), nullable=False, comment="模块名称")
    module_code = Column(String(40), nullable=True, comment="模块编码")
    category = Column(String(50), nullable=True, comment="模块类别")
    description = Column(Text, nullable=True, comment="描述")
    typical_components = Column(JSON, nullable=True, comment="典型组成(JSON)")
    ref_cost = Column(Numeric(14, 2), nullable=True, comment="参考成本")
    source_count = Column(Integer, nullable=False, default=1, comment="来源项目计数")
    usage_count = Column(Integer, nullable=False, default=0, comment="引用次数")
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="负责人")
    owner_dept_id = Column(Integer, ForeignKey("departments.id"), nullable=True, comment="负责部门")
    current_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id", use_alter=True, name="fk_asm_current_version"),
        nullable=True,
        comment="当前推荐版本",
    )
    replacement_module_id = Column(
        Integer,
        ForeignKey("ai_standard_modules.id"),
        nullable=True,
        comment="替代模块",
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")

    versions = relationship(
        "AiModuleVersion",
        back_populates="module",
        foreign_keys="AiModuleVersion.module_id",
        cascade="all, delete-orphan",
        lazy="select",
    )
    replacement_module = relationship(
        "AiStandardModule",
        remote_side="AiStandardModule.id",
        foreign_keys=[replacement_module_id],
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "module_name", name="uq_asm_tenant_name"),
        UniqueConstraint("tenant_id", "module_code", name="uq_asm_tenant_code"),
        Index("ix_asm_tenant_category", "tenant_id", "category"),
        Index("ix_asm_tenant_owner", "tenant_id", "owner_id"),
        {"sqlite_autoincrement": True},
    )


class AiModuleVersion(Base, TimestampMixin):
    """模块版本快照（接口、参数、工时、验收等）。"""

    __tablename__ = "ai_module_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_id = Column(
        Integer,
        ForeignKey("ai_standard_modules.id"),
        nullable=False,
        comment="模块ID",
    )
    version = Column(String(20), nullable=False, comment="版本号如 v1.0")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/REVIEWED/RECOMMENDED/DEPRECATED",
    )
    submitted_at = Column(DateTime, nullable=True, comment="提交评审时间")
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="提交人")
    interface_spec_json = Column(JSON, nullable=True, comment="接口规格")
    parameters_json = Column(JSON, nullable=True, comment="参数定义")
    conditions_json = Column(JSON, nullable=True, comment="适用条件")
    labor_json = Column(JSON, nullable=True, comment="工时拆解")
    acceptance_json = Column(JSON, nullable=True, comment="验收标准")
    child_versions_json = Column(JSON, nullable=True, comment="子模块版本引用")
    cost_snapshot_json = Column(JSON, nullable=True, comment="成本快照")
    change_note = Column(Text, nullable=True, comment="变更说明")
    source_project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, comment="来源项目")
    contributors_json = Column(JSON, nullable=True, comment="贡献者")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="核准人")
    approved_at = Column(DateTime, nullable=True, comment="核准时间")

    module = relationship(
        "AiStandardModule",
        back_populates="versions",
        foreign_keys=[module_id],
    )
    bom_items = relationship(
        "AiModuleBomItem",
        back_populates="module_version",
        cascade="all, delete-orphan",
        lazy="select",
    )
    assets = relationship(
        "AiModuleAsset",
        back_populates="module_version",
        cascade="all, delete-orphan",
        lazy="select",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "module_id", "version", name="uq_amv_tenant_mod_ver"),
        Index("ix_amv_tenant_status", "tenant_id", "status"),
        Index("ix_amv_module", "module_id"),
        {"sqlite_autoincrement": True},
    )


class AiModuleBomItem(Base, TimestampMixin):
    """模块版本 BOM 行。"""

    __tablename__ = "ai_module_bom_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id"),
        nullable=False,
        comment="模块版本ID",
    )
    line_no = Column(Integer, nullable=False, comment="行号")
    parent_line_no = Column(Integer, nullable=True, comment="父行号")
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True, comment="物料ID")
    material_code = Column(String(64), nullable=True, comment="物料编码")
    quantity = Column(Numeric(14, 4), nullable=True, comment="数量")
    quantity_param = Column(String(64), nullable=True, comment="数量参数名")
    unit = Column(String(20), nullable=True, comment="单位")
    cost_category = Column(String(40), nullable=True, comment="成本类别")
    is_optional = Column(Boolean, nullable=False, default=False, comment="是否可选件")

    module_version = relationship("AiModuleVersion", back_populates="bom_items")
    avl_items = relationship(
        "AiModuleAvlItem",
        back_populates="bom_item",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        Index("ix_ambi_version_line", "module_version_id", "line_no"),
        Index("ix_ambi_tenant_material", "tenant_id", "material_id"),
        {"sqlite_autoincrement": True},
    )


class AiModuleAvlItem(Base, TimestampMixin):
    """模块 BOM 行 AVL（品牌/供应商优先序）。"""

    __tablename__ = "ai_module_avl_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_bom_item_id = Column(
        Integer,
        ForeignKey("ai_module_bom_items.id"),
        nullable=False,
        comment="模块BOM行ID",
    )
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True, comment="物料ID")
    brand = Column(String(100), nullable=True, comment="品牌")
    supplier_avl_entry_id = Column(
        Integer,
        ForeignKey("supplier_avl_entries.id"),
        nullable=True,
        comment="供应商AVL条目",
    )
    priority = Column(Integer, nullable=False, default=1, comment="优先级")
    valid_from = Column(Date, nullable=True, comment="生效日")
    valid_to = Column(Date, nullable=True, comment="失效日")

    bom_item = relationship("AiModuleBomItem", back_populates="avl_items")

    __table_args__ = (
        Index("ix_amai_bom_item", "module_bom_item_id"),
        Index("ix_amai_tenant_priority", "tenant_id", "priority"),
        {"sqlite_autoincrement": True},
    )


class AiModuleAsset(Base, TimestampMixin):
    """模块版本关联资产（文档/外部对象）。"""

    __tablename__ = "ai_module_assets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id"),
        nullable=False,
        comment="模块版本ID",
    )
    asset_type = Column(String(40), nullable=False, comment="资产类型")
    document_id = Column(Integer, ForeignKey("project_documents.id"), nullable=True, comment="文档ID")
    external_type = Column(String(40), nullable=True, comment="外部类型")
    external_id = Column(String(128), nullable=True, comment="外部ID")
    asset_revision = Column(String(40), nullable=True, comment="修订号")
    checksum = Column(String(64), nullable=True, comment="校验和")
    confidentiality = Column(String(24), nullable=True, comment="保密级别")

    module_version = relationship("AiModuleVersion", back_populates="assets")

    __table_args__ = (
        Index("ix_ama_version_type", "module_version_id", "asset_type"),
        Index("ix_ama_tenant_doc", "tenant_id", "document_id"),
        {"sqlite_autoincrement": True},
    )


class AiModuleCandidate(Base, TimestampMixin):
    """从历史项目挖掘的模块候选。"""

    __tablename__ = "ai_module_candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    job_id = Column(String(64), nullable=False, comment="挖掘任务ID")
    candidate_json = Column(JSON, nullable=True, comment="候选模块结构")
    source_projects_json = Column(JSON, nullable=True, comment="来源项目列表")
    source_bom_items_json = Column(JSON, nullable=True, comment="来源BOM行")
    support_count = Column(Integer, nullable=False, default=0, comment="支持项目数")
    similarity = Column(Numeric(8, 4), nullable=True, comment="相似度")
    status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="PENDING/ADOPTED/REJECTED",
    )
    target_module_id = Column(
        Integer,
        ForeignKey("ai_standard_modules.id"),
        nullable=True,
        comment="采纳后模块ID",
    )
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="评审人")
    reviewed_at = Column(DateTime, nullable=True, comment="评审时间")

    __table_args__ = (
        Index("ix_amc_tenant_status", "tenant_id", "status"),
        Index("ix_amc_job", "tenant_id", "job_id"),
        {"sqlite_autoincrement": True},
    )


class ModuleUsage(Base, TimestampMixin):
    """项目/机台中对标准模块的引用记录。"""

    __tablename__ = "module_usages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    flow_id = Column(Integer, nullable=True, comment="流程ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=True, comment="机台ID")
    station_code = Column(String(40), nullable=True, comment="工位编码")
    module_id = Column(
        Integer,
        ForeignKey("ai_standard_modules.id"),
        nullable=True,
        comment="模块ID",
    )
    module_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id"),
        nullable=True,
        comment="模块版本ID",
    )
    version_label = Column(String(40), nullable=True, comment="版本标签")
    quantity = Column(Numeric(14, 4), nullable=True, comment="数量")
    parameters_json = Column(JSON, nullable=True, comment="实例参数")
    decision = Column(String(40), nullable=True, comment="选用决策")
    nonreuse_reason = Column(Text, nullable=True, comment="未复用原因")
    candidate_for_library = Column(Boolean, nullable=False, default=False, comment="是否候选入库")
    delta_json = Column(JSON, nullable=True, comment="相对标准版的差异")
    snapshot_json = Column(JSON, nullable=True, comment="现场快照")
    risk_ack_json = Column(JSON, nullable=True, comment="风险确认")
    status = Column(String(24), nullable=True, comment="状态")

    history_items = relationship(
        "ModuleUsageHistoryItem",
        back_populates="module_usage",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    issue_links = relationship(
        "ModuleIssueLink",
        back_populates="module_usage",
        lazy="select",
    )

    __table_args__ = (
        Index("ix_mu_tenant_project", "tenant_id", "project_id"),
        Index("ix_mu_tenant_module", "tenant_id", "module_id"),
        Index("ix_mu_machine", "machine_id"),
        {"sqlite_autoincrement": True},
    )


class ModuleUsageHistoryItem(Base, TimestampMixin):
    """模块用法与 BOM/基线行的对应关系。"""

    __tablename__ = "module_usage_history_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    module_usage_id = Column(
        Integer,
        ForeignKey("module_usages.id"),
        nullable=False,
        comment="模块用法ID",
    )
    bom_item_id = Column(Integer, ForeignKey("bom_items.id"), nullable=True, comment="BOM行ID")
    baseline_item_id = Column(
        Integer,
        ForeignKey("bom_baseline_items.id"),
        nullable=True,
        comment="基线行ID",
    )

    module_usage = relationship("ModuleUsage", back_populates="history_items")

    __table_args__ = (
        Index("ix_muhi_usage", "module_usage_id"),
        Index("ix_muhi_bom", "bom_item_id"),
        {"sqlite_autoincrement": True},
    )


class ModuleIssueLink(Base, TimestampMixin):
    """ECN/现场问题与模块版本的关联。"""

    __tablename__ = "module_issue_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    source_type = Column(String(24), nullable=False, comment="ECN/FIELD_ISSUE")
    source_id = Column(Integer, nullable=False, comment="来源单据ID")
    module_id = Column(
        Integer,
        ForeignKey("ai_standard_modules.id"),
        nullable=True,
        comment="模块ID",
    )
    module_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id"),
        nullable=True,
        comment="模块版本ID",
    )
    module_usage_id = Column(
        Integer,
        ForeignKey("module_usages.id"),
        nullable=True,
        comment="模块用法ID",
    )
    cause_code = Column(String(40), nullable=True, comment="原因代码")
    severity = Column(String(20), nullable=True, comment="严重度")
    conditions_json = Column(JSON, nullable=True, comment="复现条件")
    symptom = Column(Text, nullable=True, comment="现象")
    prevention = Column(Text, nullable=True, comment="预防措施")
    fixed_in_version_id = Column(
        Integer,
        ForeignKey("ai_module_versions.id"),
        nullable=True,
        comment="修复版本ID",
    )
    pitfall_id = Column(Integer, ForeignKey("pitfalls.id"), nullable=True, comment="踩坑条目ID")
    status = Column(String(24), nullable=True, comment="状态")
    verified_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="验证人")
    verified_at = Column(DateTime, nullable=True, comment="验证时间")

    module_usage = relationship("ModuleUsage", back_populates="issue_links")
    cost_allocations = relationship(
        "ModuleCostAllocation",
        back_populates="issue_link",
        cascade="all, delete-orphan",
        lazy="select",
    )

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "source_type",
            "source_id",
            "module_version_id",
            name="uq_mil_tenant_source_ver",
        ),
        Index("ix_mil_tenant_module", "tenant_id", "module_id"),
        Index("ix_mil_source", "source_type", "source_id"),
        {"sqlite_autoincrement": True},
    )


class ModuleCostAllocation(Base, TimestampMixin):
    """问题关联模块的成本分摊。"""

    __tablename__ = "module_cost_allocations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    issue_link_id = Column(
        Integer,
        ForeignKey("module_issue_links.id"),
        nullable=False,
        comment="问题关联ID",
    )
    cost_source_type = Column(String(40), nullable=False, comment="成本来源类型")
    cost_source_id = Column(Integer, nullable=False, comment="成本来源ID")
    canonical_cost_key = Column(String(80), nullable=False, comment="标准成本键")
    ratio = Column(Numeric(8, 4), nullable=True, comment="分摊比例")
    amount = Column(Numeric(14, 2), nullable=True, comment="分摊金额")

    issue_link = relationship("ModuleIssueLink", back_populates="cost_allocations")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "issue_link_id",
            "canonical_cost_key",
            name="uq_mca_issue_key",
        ),
        Index("ix_mca_cost_source", "tenant_id", "cost_source_type", "cost_source_id"),
        {"sqlite_autoincrement": True},
    )


class ModuleReuseGateSetting(Base, TimestampMixin):
    """租户级模块复用门禁阈值（默认关闭以兼容存量）。"""

    __tablename__ = "module_reuse_gate_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer,
        ForeignKey("tenants.id"),
        nullable=False,
        unique=True,
        comment="租户ID",
    )
    enabled = Column(Boolean, nullable=False, default=False, comment="是否启用门禁")
    station_threshold_pct = Column(
        Numeric(5, 2),
        nullable=False,
        default=40,
        comment="工位复用率阈值(%)",
    )
    amount_threshold_pct = Column(
        Numeric(5, 2),
        nullable=False,
        default=40,
        comment="金额复用率阈值(%)",
    )
    require_reason_for_custom_new = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="全新定制是否必须填原因",
    )

    __table_args__ = ({"sqlite_autoincrement": True},)


class ModuleSelectionBaseline(Base, TimestampMixin):
    """售前选型冻结基线（按 flow 一条 ACTIVE）。"""

    __tablename__ = "module_selection_baselines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    flow_id = Column(Integer, nullable=False, comment="售前流程ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, comment="关联项目")
    status = Column(String(24), nullable=False, default="ACTIVE", comment="ACTIVE/SUPERSEDED")
    snapshot_json = Column(JSON, nullable=True, comment="工位+模块版本+成本快照")
    reuse_rate_station = Column(Numeric(8, 4), nullable=True, comment="工位复用率")
    reuse_rate_amount = Column(Numeric(8, 4), nullable=True, comment="金额复用率")
    total_cost = Column(Numeric(14, 2), nullable=True, comment="估算总成本")
    max_lead_days = Column(Integer, nullable=True, comment="最大交期天数")
    pending_quote_count = Column(Integer, nullable=True, comment="待询价行数")
    frozen_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="冻结人")
    frozen_at = Column(DateTime, nullable=True, comment="冻结时间")

    __table_args__ = (
        # ACTIVE 每 flow 唯一由服务层冻结时校验；索引便于查询
        Index("ix_msb_tenant_flow_status", "tenant_id", "flow_id", "status"),
        {"sqlite_autoincrement": True},
    )


class ModuleReuseOverrideRequest(Base, TimestampMixin):
    """复用率未达标时的放行 override 审批单。"""

    __tablename__ = "module_reuse_override_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    bom_id = Column(Integer, nullable=True, comment="BOM头ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), nullable=True, comment="机台ID")
    status = Column(String(24), nullable=False, default="DRAFT", comment="审批状态")
    reuse_rate_station = Column(Numeric(8, 4), nullable=True, comment="提交时工位复用率")
    reuse_rate_amount = Column(Numeric(8, 4), nullable=True, comment="提交时金额复用率")
    threshold_station = Column(Numeric(5, 2), nullable=True, comment="工位阈值快照")
    threshold_amount = Column(Numeric(5, 2), nullable=True, comment="金额阈值快照")
    custom_new_count = Column(Integer, nullable=True, comment="全新定制工位数")
    technical_reason = Column(Text, nullable=False, comment="技术原因说明")
    approval_instance_id = Column(
        Integer,
        ForeignKey("approval_instances.id"),
        nullable=True,
        comment="审批实例ID",
    )
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="提交人")
    submitted_at = Column(DateTime, nullable=True, comment="提交时间")
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="决裁人")
    decided_at = Column(DateTime, nullable=True, comment="决裁时间")
    gate_snapshot_json = Column(JSON, nullable=True, comment="门禁计算快照")

    __table_args__ = (
        Index("ix_mror_tenant_project", "tenant_id", "project_id"),
        Index("ix_mror_tenant_status", "tenant_id", "status"),
        {"sqlite_autoincrement": True},
    )


# 兼容导出：激励模型独立文件，保持 from app.models.standard_module 可用
from app.models.module_incentive import (  # noqa: E402
    DEFAULT_HIGH_REUSE_THRESHOLD,
    DEFAULT_PUBLISH_POINTS,
    DEFAULT_QUALITY_DEDUCT_CRITICAL,
    DEFAULT_QUALITY_DEDUCT_HIGH,
    DEFAULT_REUSE_POINTS,
    INCENTIVE_SCORE_TYPES,
    ModuleContributionLedger,
    ModuleIncentiveRule,
)

__all__ = [
    "MODULE_CATEGORIES",
    "CATEGORY_ALIASES",
    "VERSION_STATUSES",
    "CANDIDATE_STATUSES",
    "ISSUE_SOURCE_TYPES",
    "REUSE_MODES",
    "PUBLISHED_VERSION_STATUS",
    "DEFAULT_REUSE_THRESHOLD_PCT",
    "OVERRIDE_STATUSES",
    "BASELINE_STATUSES",
    "AiStandardModule",
    "AiModuleVersion",
    "AiModuleBomItem",
    "AiModuleAvlItem",
    "AiModuleAsset",
    "AiModuleCandidate",
    "ModuleUsage",
    "ModuleUsageHistoryItem",
    "ModuleIssueLink",
    "ModuleCostAllocation",
    "ModuleReuseGateSetting",
    "ModuleSelectionBaseline",
    "ModuleReuseOverrideRequest",
    "INCENTIVE_SCORE_TYPES",
    "DEFAULT_PUBLISH_POINTS",
    "DEFAULT_REUSE_POINTS",
    "DEFAULT_QUALITY_DEDUCT_HIGH",
    "DEFAULT_QUALITY_DEDUCT_CRITICAL",
    "DEFAULT_HIGH_REUSE_THRESHOLD",
    "ModuleIncentiveRule",
    "ModuleContributionLedger",
]

