# -*- coding: utf-8 -*-
"""非标自动化验收止损闭环模型：窝工留痕、烧钱预警、技术协议指标、超期催签。"""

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


class AcceptanceLossTenantConfig(Base, TimestampMixin):
    """租户级止损配置（烧钱阈值 / FAT 硬门禁开关）。"""

    __tablename__ = "acceptance_loss_tenant_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, unique=True, comment="租户ID"
    )
    burn_yellow_pct = Column(
        Numeric(5, 2), nullable=False, default=80, comment="调试预算黄灯阈值(%)"
    )
    burn_red_pct = Column(
        Numeric(5, 2), nullable=False, default=100, comment="调试预算红灯止损阈值(%)"
    )
    fat_hard_gate_enabled = Column(
        Boolean, nullable=False, default=False, comment="是否启用发货前FAT核心指标硬门禁"
    )
    default_free_commissioning_man_days = Column(
        Numeric(10, 2), comment="默认合同免费现场调试人天（未在项目/合同配置时回退）"
    )
    default_acceptance_cycle_days = Column(
        Integer, comment="默认合同约定验收周期（天）"
    )
    default_deemed_acceptance_trigger_days = Column(
        Integer, comment="默认视同验收触发天数"
    )
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最近更新人")

    __table_args__ = ({"comment": "验收止损租户配置"},)


class ProjectAcceptanceTerms(Base, TimestampMixin):
    """项目/合同维度验收与驻场条款。"""

    __tablename__ = "project_acceptance_terms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    contract_id = Column(Integer, ForeignKey("contracts.id"), comment="合同ID")
    free_commissioning_man_days = Column(
        Numeric(10, 2), comment="合同约定免费现场调试人天（空=不强拦）"
    )
    overage_daily_rate = Column(
        Numeric(14, 2), comment="超期驻场服务费日单价（元/人天）"
    )
    acceptance_cycle_days = Column(Integer, comment="合同约定验收周期（天）")
    deemed_acceptance_trigger_days = Column(
        Integer, comment="视同验收触发天数（到场/试产后）"
    )
    deemed_acceptance_clause = Column(Text, comment="视同验收条款说明")
    equipment_arrival_date = Column(Date, comment="设备到场日")
    trial_production_date = Column(Date, comment="上线试产日")
    remark = Column(Text, comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最近更新人")

    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", name="uq_proj_acceptance_terms"),
        Index("idx_proj_acceptance_terms_project", "tenant_id", "project_id"),
        {"comment": "项目验收与驻场条款"},
    )


class FieldStandbyRecord(Base, TimestampMixin):
    """客户原因停工/待料单（窝工留痕）。"""

    __tablename__ = "field_standby_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    standby_no = Column(String(50), nullable=False, comment="窝工单号")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    task_id = Column(
        Integer, ForeignKey("field_tasks.id", ondelete="SET NULL"), comment="关联现场任务"
    )
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="机台ID")
    reason_code = Column(
        String(40),
        nullable=False,
        comment="MISSING_MATERIAL/MISSING_UTILITIES/UPSTREAM_NOT_READY/CUSTOMER_SCHEDULE/OTHER",
    )
    reason_detail = Column(Text, comment="原因说明")
    started_at = Column(DateTime, nullable=False, comment="停工开始时间")
    ended_at = Column(DateTime, comment="停工结束时间")
    standby_hours = Column(Numeric(10, 2), default=0, comment="窝工工时")
    standby_man_days = Column(Numeric(10, 2), default=0, comment="窝工人天")
    travel_expense_amount = Column(Numeric(14, 2), default=0, comment="窝工差旅费用")
    photo_urls = Column(Text, comment="现场照片URL，逗号分隔")
    remark = Column(Text, comment="备注")
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="OPEN/CONFIRMED/VOID",
    )
    customer_signer_name = Column(String(100), comment="客户确认签字人")
    customer_signed_at = Column(DateTime, comment="客户确认时间")
    signature_image = Column(Text, comment="客户签字图片")
    signature_digest = Column(String(64), comment="签字SHA-256摘要")
    confirmed_by = Column(Integer, ForeignKey("users.id"), comment="内部确认人")
    confirmed_at = Column(DateTime, comment="内部确认时间")
    # 成本口径：经确认后标记为客户原因，与内部超支剥离；终验后切入期间费用
    is_customer_cause = Column(
        Boolean, nullable=False, default=True, comment="是否客户原因（默认是）"
    )
    excluded_from_internal_overrun = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="确认后从内部执行超支统计中剥离",
    )
    period_expense_routed = Column(
        Boolean, nullable=False, default=False, comment="是否已切入售后/期间费用"
    )
    project_cost_id = Column(Integer, comment="归集到的 project_costs.id（终验前）")
    post_acceptance_expense_id = Column(
        Integer, comment="归集到的 post_acceptance_expenses.id（终验后）"
    )
    created_by = Column(Integer, ForeignKey("users.id"), comment="填报人")

    task = relationship("FieldTask", foreign_keys=[task_id])

    __table_args__ = (
        UniqueConstraint("tenant_id", "standby_no", name="uq_field_standby_no_tenant"),
        Index("idx_field_standby_project", "tenant_id", "project_id", "status"),
        Index("idx_field_standby_task", "task_id"),
        Index("idx_field_standby_reason", "tenant_id", "reason_code"),
        {"comment": "客户原因窝工/待料单"},
    )


class FieldCommissioningBurnAlert(Base, TimestampMixin):
    """现场调试预算烧钱预警。"""

    __tablename__ = "field_commissioning_burn_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    alert_level = Column(String(20), nullable=False, comment="YELLOW/RED")
    burn_rate_pct = Column(Numeric(8, 2), nullable=False, comment="预算消耗率(%)")
    budget_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="调试预算")
    actual_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="实际已发生")
    predicted_overrun = Column(Numeric(14, 2), default=0, comment="超支预测金额")
    customer_standby_ratio_pct = Column(
        Numeric(8, 2), default=0, comment="客户原因窝工占比(%)"
    )
    open_issue_count = Column(Integer, default=0, comment="主要未清问题数")
    budget_source = Column(
        String(40),
        comment="预算来源: BUDGET_ITEM_FIELD_SERVICE/TASK_BUDGET/PROJECT_RATIO",
    )
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="OPEN/ACKNOWLEDGED/RESOLVED",
    )
    intervention_note = Column(Text, comment="介入记录")
    stop_loss_action = Column(Text, comment="止损动作")
    handled_by = Column(Integer, ForeignKey("users.id"), comment="处理人")
    handled_at = Column(DateTime, comment="处理时间")
    alert_record_id = Column(Integer, comment="关联 AlertRecord.id")

    __table_args__ = (
        Index("idx_fc_burn_alert_project", "tenant_id", "project_id", "status"),
        Index("idx_fc_burn_alert_level", "tenant_id", "alert_level", "status"),
        {"comment": "现场调试烧钱预警"},
    )


class TechAgreementMetric(Base, TimestampMixin):
    """技术协议核心验收指标（项目或模板级）。"""

    __tablename__ = "tech_agreement_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    template_id = Column(
        Integer, ForeignKey("acceptance_templates.id"), comment="验收模板ID"
    )
    metric_code = Column(String(50), nullable=False, comment="指标编码")
    metric_name = Column(String(200), nullable=False, comment="指标名称")
    standard_value = Column(String(100), comment="标准值")
    unit = Column(String(20), comment="单位")
    premise_text = Column(Text, comment="来料公差等前提说明")
    is_exclusion = Column(
        Boolean, nullable=False, default=False, comment="是否明确排除项"
    )
    is_core = Column(Boolean, nullable=False, default=True, comment="是否核心验收指标")
    acceptance_phase = Column(
        String(20), default="FAT", comment="适用阶段 FAT/SAT/FINAL"
    )
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    __table_args__ = (
        Index("idx_tech_metric_project", "tenant_id", "project_id"),
        Index("idx_tech_metric_template", "tenant_id", "template_id"),
        Index("idx_tech_metric_core", "tenant_id", "is_core", "acceptance_phase"),
        {"comment": "技术协议核心验收指标"},
    )


class AcceptanceReminderLog(Base, TimestampMixin):
    """超期未验收 / 视同验收催签记录。"""

    __tablename__ = "acceptance_reminder_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="机台ID")
    reminder_type = Column(
        String(40),
        nullable=False,
        default="OVERDUE_ACCEPTANCE",
        comment="OVERDUE_ACCEPTANCE/DEEMED_ACCEPTANCE/APPROACHING",
    )
    days_running = Column(Integer, comment="已运行天数")
    risk_level = Column(String(20), default="HIGH", comment="MEDIUM/HIGH/CRITICAL")
    summary_text = Column(Text, nullable=False, comment="催签/发函摘要文本")
    action_note = Column(Text, comment="催签动作说明")
    created_by = Column(Integer, ForeignKey("users.id"), comment="登记人")

    __table_args__ = (
        Index("idx_acceptance_reminder_project", "tenant_id", "project_id"),
        Index("idx_acceptance_reminder_type", "tenant_id", "reminder_type"),
        {"comment": "超期未验收催签台账"},
    )


class FatShipmentGateOverride(Base, TimestampMixin):
    """FAT 硬门禁特批/带条件放行留痕。"""

    __tablename__ = "fat_shipment_gate_overrides"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID"
    )
    delivery_order_id = Column(Integer, comment="发货单ID")
    reason = Column(Text, nullable=False, comment="特批/带条件放行原因")
    conditions = Column(Text, comment="放行条件")
    failed_metric_snapshot = Column(Text, comment="未通过核心指标快照JSON")
    submitted_by = Column(Integer, ForeignKey("users.id"), comment="特批申请人")
    approved_by = Column(Integer, ForeignKey("users.id"), comment="特批人")
    approved_at = Column(DateTime, comment="特批时间")
    approval_status = Column(
        String(20), nullable=False, default="PENDING", comment="PENDING/APPROVED/REJECTED"
    )
    approval_instance_id = Column(Integer, comment="统一审批实例ID")
    is_active = Column(Boolean, nullable=False, default=False, comment="审批通过后才生效")

    __table_args__ = (
        Index("idx_fat_gate_override_project", "tenant_id", "project_id", "is_active"),
        {"comment": "FAT发货门禁特批放行"},
    )
