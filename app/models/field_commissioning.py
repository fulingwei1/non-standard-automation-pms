# -*- coding: utf-8 -*-
"""现场调试任务、签到、检查清单、问题、工时差旅与客户确认模型。"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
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


class FieldTask(Base, TimestampMixin):
    """现场调试任务表（支持厂内 FAT / 现场 SAT）。"""

    __tablename__ = "field_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    # 唯一性按租户隔离：与 confirmation_no / entry_no 一致使用 (tenant_id, task_no)
    task_no = Column(String(50), nullable=False, comment="现场任务编号")
    customer_name = Column(String(200), nullable=False, comment="客户名称")
    project_name = Column(String(200), nullable=False, comment="项目名称")
    project_id = Column(Integer, ForeignKey("projects.id"), comment="关联项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="关联机台ID")
    phase = Column(
        String(20),
        nullable=False,
        default="SAT",
        server_default="SAT",
        comment="阶段：FAT/SAT/FIELD",
    )
    address = Column(String(500), nullable=False, comment="现场地址")
    status = Column(String(20), default="pending", comment="状态")
    assigned_to = Column(String(100), comment="负责人（兼容旧字段）")
    assigned_user_id = Column(Integer, ForeignKey("users.id"), comment="负责人用户ID")
    scheduled_date = Column(Date, comment="计划日期")
    progress = Column(Integer, default=0, comment="进度百分比")
    progress_note = Column(Text, comment="进度/完工说明")
    completion_signature = Column(Text, comment="完工签名（兼容旧字段）")
    completion_time = Column(DateTime, comment="完工时间")
    labor_budget_hours = Column(
        Numeric(10, 2), default=0, comment="现场调试工时预算（小时）"
    )
    travel_budget_amount = Column(
        Numeric(14, 2), default=0, comment="差旅费用预算（元）"
    )
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    checkins = relationship("FieldCheckin", back_populates="task")
    issues = relationship("FieldIssue", back_populates="task")
    checklist_items = relationship(
        "FieldChecklistItem",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    time_expenses = relationship(
        "FieldTimeExpense",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    confirmations = relationship(
        "FieldCustomerConfirmation",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "task_no", name="uq_field_task_no_tenant"),
        Index("idx_field_tasks_status", "status"),
        Index("idx_field_tasks_assigned_to", "assigned_to"),
        Index("idx_field_tasks_scheduled_date", "scheduled_date"),
        Index("idx_field_tasks_project", "tenant_id", "project_id"),
        Index("idx_field_tasks_phase", "tenant_id", "phase"),
        Index("idx_field_tasks_assignee", "tenant_id", "assigned_user_id"),
        {"comment": "现场调试任务"},
    )


class FieldCheckin(Base, TimestampMixin):
    """现场调试签到记录表。"""

    __tablename__ = "field_checkins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_id = Column(Integer, ForeignKey("field_tasks.id"), nullable=False, comment="任务ID")
    user_id = Column(String(100), nullable=False, comment="签到用户")
    latitude = Column(Float, nullable=False, comment="纬度")
    longitude = Column(Float, nullable=False, comment="经度")
    checkin_time = Column(DateTime, comment="签到时间")

    task = relationship("FieldTask", back_populates="checkins")

    __table_args__ = (Index("idx_field_checkins_task_id", "task_id"),)


class FieldIssue(Base, TimestampMixin):
    """现场调试问题记录表。"""

    __tablename__ = "field_issues"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_id = Column(Integer, ForeignKey("field_tasks.id"), nullable=False, comment="任务ID")
    title = Column(String(200), comment="问题标题")
    description = Column(Text, nullable=False, comment="问题描述/故障现象")
    category = Column(
        String(30),
        default="MECHANICAL",
        comment="分类：MECHANICAL/ELECTRICAL/SOFTWARE/PROCESS/CUSTOMER_SITE",
    )
    responsible_dept = Column(String(100), comment="责任部门")
    photo_url = Column(Text, comment="现场图片")
    attachment_urls = Column(Text, comment="附件URL，逗号分隔")
    severity = Column(String(20), default="medium", comment="严重程度")
    status = Column(String(20), default="open", comment="状态")
    reported_by = Column(String(100), comment="上报人")
    reported_at = Column(DateTime, comment="上报时间")
    resolved_at = Column(DateTime, comment="解决时间")
    resolution_note = Column(Text, comment="解决说明")
    root_cause = Column(Text, comment="根因")
    solution = Column(Text, comment="处理方案")
    machine_model = Column(String(100), comment="机型标签")
    module_tag = Column(String(100), comment="模块标签")
    ecn_id = Column(Integer, comment="关联ECN ID")
    ecn_no = Column(String(50), comment="关联ECN编号")
    knowledge_entry_id = Column(Integer, comment="知识库条目ID")

    task = relationship("FieldTask", back_populates="issues")

    __table_args__ = (
        Index("idx_field_issues_task_id", "task_id"),
        Index("idx_field_issues_status", "status"),
        Index("idx_field_issues_severity", "severity"),
        Index("idx_field_issues_category", "tenant_id", "category"),
        Index("idx_field_issues_ecn", "ecn_id"),
        {"comment": "现场调试问题"},
    )


class FieldChecklistItem(Base, TimestampMixin):
    """现场调试任务挂接的结构化检查项（通过/不通过/整改中）。"""

    __tablename__ = "field_checklist_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_id = Column(
        Integer, ForeignKey("field_tasks.id", ondelete="CASCADE"), nullable=False, comment="任务ID"
    )
    item_code = Column(String(50), nullable=False, comment="检查项编码")
    item_name = Column(String(200), nullable=False, comment="检查项名称")
    item_group = Column(String(40), default="GENERAL", comment="分组")
    result_status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING/PASS/FAIL/RECTIFYING",
    )
    photo_urls = Column(Text, comment="拍照附件URL，逗号分隔")
    signed_by = Column(String(100), comment="签字人姓名")
    signed_at = Column(DateTime, comment="签字时间")
    is_signed = Column(Boolean, nullable=False, default=False, comment="是否已签字")
    remark = Column(Text, comment="备注")
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")
    checked_by = Column(Integer, ForeignKey("users.id"), comment="检查人")
    checked_at = Column(DateTime, comment="检查时间")

    task = relationship("FieldTask", back_populates="checklist_items")

    __table_args__ = (
        UniqueConstraint("task_id", "item_code", name="uq_field_checklist_item_code"),
        Index("idx_field_checklist_task", "task_id"),
        Index("idx_field_checklist_status", "task_id", "result_status"),
        {"comment": "现场调试检查项"},
    )


class FieldTimeExpense(Base, TimestampMixin):
    """现场调试工时与差旅费用填报。"""

    __tablename__ = "field_time_expenses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    task_id = Column(
        Integer, ForeignKey("field_tasks.id", ondelete="CASCADE"), nullable=False, comment="任务ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    expense_date = Column(Date, nullable=False, comment="发生日期")
    labor_hours = Column(Numeric(10, 2), default=0, comment="调试工时（小时）")
    travel_transport = Column(Numeric(14, 2), default=0, comment="交通费")
    travel_lodging = Column(Numeric(14, 2), default=0, comment="住宿费")
    travel_allowance = Column(Numeric(14, 2), default=0, comment="补贴")
    travel_other = Column(Numeric(14, 2), default=0, comment="其他差旅")
    total_travel_amount = Column(Numeric(14, 2), default=0, comment="差旅合计")
    labor_cost_amount = Column(Numeric(14, 2), default=0, comment="工时成本金额")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="填报人")
    project_cost_id = Column(Integer, comment="归集到的 project_costs.id")
    period_expense_routed = Column(
        Boolean, nullable=False, default=False, comment="是否已按终验红线切入期间费用"
    )

    task = relationship("FieldTask", back_populates="time_expenses")

    __table_args__ = (
        Index("idx_field_expense_task", "task_id"),
        Index("idx_field_expense_project", "tenant_id", "project_id", "expense_date"),
        {"comment": "现场调试工时差旅"},
    )


class FieldCustomerConfirmation(Base, TimestampMixin):
    """客户现场阶段签字确认单（SHA-256 存证）。"""

    __tablename__ = "field_customer_confirmations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    confirmation_no = Column(String(50), nullable=False, comment="确认单号")
    task_id = Column(
        Integer, ForeignKey("field_tasks.id", ondelete="CASCADE"), nullable=False, comment="任务ID"
    )
    project_id = Column(Integer, ForeignKey("projects.id"), comment="项目ID")
    phase = Column(String(20), nullable=False, default="SAT", comment="FAT/SAT")
    signer_name = Column(String(100), nullable=False, comment="签字人")
    signed_at = Column(DateTime, nullable=False, comment="签字时间")
    signature_image = Column(Text, comment="手写电子签名图片（data URL 或路径）")
    site_photo_urls = Column(Text, comment="现场照片URL，逗号分隔")
    signature_digest = Column(String(64), nullable=False, comment="SHA-256 存证摘要")
    remark = Column(Text, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), comment="提交人")
    acceptance_order_id = Column(
        Integer, ForeignKey("acceptance_orders.id"), comment="衔接的验收单ID"
    )
    linked_to_final_check = Column(
        Boolean, nullable=False, default=False, comment="是否已衔接终验齐套校验"
    )

    task = relationship("FieldTask", back_populates="confirmations")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "confirmation_no", name="uq_field_confirmation_no_tenant"
        ),
        Index("idx_field_confirm_task", "task_id"),
        Index("idx_field_confirm_project", "tenant_id", "project_id"),
        {"comment": "现场调试客户确认单"},
    )


class FieldCommissioningKnowledge(Base, TimestampMixin):
    """调试问题知识库条目（由关闭问题沉淀）。"""

    __tablename__ = "field_commissioning_knowledge"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True, comment="租户ID")
    entry_no = Column(String(50), nullable=False, comment="知识编号")
    title = Column(String(300), nullable=False, comment="标题")
    symptom = Column(Text, nullable=False, comment="故障现象")
    root_cause = Column(Text, comment="根因")
    solution = Column(Text, comment="处理方案")
    category = Column(String(30), comment="问题分类")
    machine_model = Column(String(100), comment="机型标签")
    module_tag = Column(String(100), comment="模块标签")
    source_issue_id = Column(Integer, comment="来源问题ID")
    source_task_id = Column(Integer, comment="来源任务ID")
    source_project_id = Column(Integer, ForeignKey("projects.id"), comment="来源项目ID")
    tags = Column(Text, comment="标签，逗号分隔")
    created_by = Column(Integer, ForeignKey("users.id"), comment="沉淀人")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "entry_no", name="uq_field_knowledge_no_tenant"
        ),
        Index("idx_field_knowledge_model", "tenant_id", "machine_model"),
        Index("idx_field_knowledge_category", "tenant_id", "category"),
        {"comment": "调试问题知识库"},
    )
