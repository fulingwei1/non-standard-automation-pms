# -*- coding: utf-8 -*-
"""FAT/SAT 标准化调试点检与缺陷闭环模型（独立模块）。"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class FatSatChecklistTemplate(Base, TimestampMixin):
    """按设备类型复用的 FAT/SAT 点检模板。"""

    __tablename__ = "fat_sat_checklist_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    template_code = Column(String(50), nullable=False, comment="模板编码")
    template_name = Column(String(200), nullable=False, comment="模板名称")
    checklist_type = Column(String(10), nullable=False, comment="FAT/SAT")
    equipment_type = Column(String(80), nullable=False, comment="设备类型")
    version = Column(String(20), nullable=False, default="1.0", comment="版本号")
    description = Column(Text, comment="模板说明")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    items = relationship(
        "FatSatChecklistTemplateItem",
        back_populates="template",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "template_code", name="uq_fat_sat_tpl_code_tenant"
        ),
        Index("ix_fat_sat_tpl_type", "tenant_id", "checklist_type"),
        Index("ix_fat_sat_tpl_equip", "tenant_id", "equipment_type"),
        {"comment": "FAT/SAT点检模板"},
    )


class FatSatChecklistTemplateItem(Base, TimestampMixin):
    """模板检查项，可标记强制阻塞项。"""

    __tablename__ = "fat_sat_checklist_template_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    template_id = Column(
        Integer,
        ForeignKey("fat_sat_checklist_templates.id", ondelete="CASCADE"),
        nullable=False,
        comment="模板ID",
    )
    item_code = Column(String(50), nullable=False, comment="检查项编码")
    item_name = Column(String(200), nullable=False, comment="检查项名称")
    item_group = Column(String(40), nullable=False, comment="分组编码")
    standard_value = Column(String(200), comment="标准值")
    check_method = Column(Text, comment="检查方法")
    acceptance_criteria = Column(Text, comment="判定标准")
    unit = Column(String(30), comment="单位")
    is_blocker = Column(Boolean, nullable=False, default=False, comment="是否强制阻塞项")
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")

    template = relationship("FatSatChecklistTemplate", back_populates="items")

    __table_args__ = (
        UniqueConstraint(
            "template_id", "item_code", name="uq_fat_sat_tpl_item_code"
        ),
        Index("ix_fat_sat_tpl_item_tpl", "template_id"),
        {"comment": "FAT/SAT点检模板项"},
    )


class FatSatChecklistRun(Base, TimestampMixin):
    """项目/设备实例化后的 FAT 或 SAT 点检执行单。"""

    __tablename__ = "fat_sat_checklist_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    run_no = Column(String(50), nullable=False, comment="执行单号")
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, comment="项目ID")
    machine_id = Column(Integer, ForeignKey("machines.id"), comment="机台ID")
    template_id = Column(
        Integer, ForeignKey("fat_sat_checklist_templates.id"), nullable=False, comment="模板ID"
    )
    checklist_type = Column(String(10), nullable=False, comment="FAT/SAT")
    equipment_type = Column(String(80), nullable=False, comment="设备类型快照")
    status = Column(String(24), nullable=False, default="DRAFT", comment="执行状态")
    planned_date = Column(Date, comment="计划日期")
    started_at = Column(DateTime, comment="开始时间")
    completed_at = Column(DateTime, comment="完成时间")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")
    remark = Column(Text, comment="备注")

    results = relationship(
        "FatSatChecklistResult",
        back_populates="run",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    defects = relationship(
        "FatSatDefect",
        back_populates="run",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    release = relationship(
        "FatSatRelease",
        back_populates="run",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "run_no", name="uq_fat_sat_run_no_tenant"),
        Index("ix_fat_sat_run_project", "tenant_id", "project_id", "checklist_type"),
        Index("ix_fat_sat_run_status", "tenant_id", "status"),
        {"comment": "FAT/SAT点检执行单"},
    )


class FatSatChecklistResult(Base, TimestampMixin):
    """执行单逐项实测结果与证据。"""

    __tablename__ = "fat_sat_checklist_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    run_id = Column(
        Integer,
        ForeignKey("fat_sat_checklist_runs.id", ondelete="CASCADE"),
        nullable=False,
        comment="执行单ID",
    )
    template_item_id = Column(
        Integer, ForeignKey("fat_sat_checklist_template_items.id"), comment="模板项ID"
    )
    item_code = Column(String(50), nullable=False, comment="检查项编码")
    item_name = Column(String(200), nullable=False, comment="检查项名称")
    item_group = Column(String(40), nullable=False, comment="分组编码")
    standard_value = Column(String(200), comment="标准值")
    actual_value = Column(String(200), comment="实测值")
    unit = Column(String(30), comment="单位")
    result_status = Column(String(20), nullable=False, default="PENDING", comment="判定")
    is_blocker = Column(Boolean, nullable=False, default=False, comment="是否强制阻塞项")
    photo_urls = Column(Text, comment="现场照片/附件URL，逗号分隔")
    checked_by = Column(Integer, ForeignKey("users.id"), comment="检测人")
    checked_at = Column(DateTime, comment="检测时间")
    remark = Column(Text, comment="备注")
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")

    run = relationship("FatSatChecklistRun", back_populates="results")
    defect = relationship(
        "FatSatDefect",
        back_populates="result",
        uselist=False,
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("run_id", "item_code", name="uq_fat_sat_result_item"),
        Index("ix_fat_sat_result_run", "run_id"),
        Index("ix_fat_sat_result_status", "run_id", "result_status"),
        {"comment": "FAT/SAT点检实测结果"},
    )


class FatSatDefect(Base, TimestampMixin):
    """不通过项自动生成的整改缺陷单。"""

    __tablename__ = "fat_sat_defects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    defect_no = Column(String(50), nullable=False, comment="缺陷单号")
    run_id = Column(
        Integer,
        ForeignKey("fat_sat_checklist_runs.id", ondelete="CASCADE"),
        nullable=False,
        comment="执行单ID",
    )
    result_id = Column(
        Integer,
        ForeignKey("fat_sat_checklist_results.id", ondelete="CASCADE"),
        nullable=False,
        comment="结果项ID",
    )
    title = Column(String(200), nullable=False, comment="缺陷标题")
    description = Column(Text, comment="缺陷描述")
    is_blocker = Column(Boolean, nullable=False, default=False, comment="是否强制阻塞项")
    status = Column(String(20), nullable=False, default="OPEN", comment="缺陷状态")
    assignee_id = Column(Integer, ForeignKey("users.id"), comment="责任人")
    due_date = Column(Date, comment="截止日")
    closed_at = Column(DateTime, comment="关闭时间")
    recheck_conclusion = Column(Text, comment="复检结论")
    rechecked_by = Column(Integer, ForeignKey("users.id"), comment="复检人")
    created_by = Column(Integer, ForeignKey("users.id"), comment="创建人")

    run = relationship("FatSatChecklistRun", back_populates="defects")
    result = relationship("FatSatChecklistResult", back_populates="defect")

    __table_args__ = (
        UniqueConstraint("tenant_id", "defect_no", name="uq_fat_sat_defect_no_tenant"),
        UniqueConstraint("result_id", name="uq_fat_sat_defect_result"),
        Index("ix_fat_sat_defect_status", "tenant_id", "status"),
        Index("ix_fat_sat_defect_run", "run_id"),
        {"comment": "FAT/SAT缺陷闭环单"},
    )


class FatSatRelease(Base, TimestampMixin):
    """内部质检/工程 + 客户代表双签放行单。"""

    __tablename__ = "fat_sat_releases"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    release_no = Column(String(50), nullable=False, comment="放行单号")
    run_id = Column(
        Integer,
        ForeignKey("fat_sat_checklist_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        comment="执行单ID",
    )
    checklist_type = Column(String(10), nullable=False, comment="FAT/SAT")
    status = Column(String(24), nullable=False, default="PENDING", comment="放行状态")
    internal_signer_id = Column(Integer, ForeignKey("users.id"), comment="内部签字人")
    internal_signed_at = Column(DateTime, comment="内部签字时间")
    internal_signature_digest = Column(String(64), comment="内部签名摘要")
    customer_signer_name = Column(String(100), comment="客户代表姓名")
    customer_signed_at = Column(DateTime, comment="客户签字时间")
    customer_signature_digest = Column(String(64), comment="客户签名摘要")
    released_at = Column(DateTime, comment="放行完成时间")
    export_snapshot = Column(Text, comment="导出清单快照JSON")

    run = relationship("FatSatChecklistRun", back_populates="release")

    __table_args__ = (
        UniqueConstraint("tenant_id", "release_no", name="uq_fat_sat_release_no_tenant"),
        Index("ix_fat_sat_release_type", "tenant_id", "checklist_type", "status"),
        {"comment": "FAT/SAT双签放行单"},
    )
