# -*- coding: utf-8 -*-
"""
北交所 IPO 内控收口：定制化研发 vs 合同履约成本硬隔离（ZG-088/145/146/160/161）

独立命名空间，最小化对公共模块的侵入。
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


class RdContractBoundaryRule(Base, TimestampMixin):
    """研发/合同履约成本边界规则（ZG-145/160）"""

    __tablename__ = "rd_contract_boundary_rules"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    rule_code = Column(String(40), nullable=False, comment="规则编码")
    rule_name = Column(String(100), nullable=False, comment="规则名称")
    project_type = Column(
        String(30),
        nullable=False,
        comment="PLATFORM_RD|CUSTOMER_CUSTOMIZED",
    )
    rd_expense_accounts = Column(
        String(64),
        nullable=False,
        default="6604/5301",
        comment="研发费用科目",
    )
    contract_cost_accounts = Column(
        String(64),
        nullable=False,
        default="1471/5001",
        comment="合同履约/生产成本科目",
    )
    description = Column(Text, nullable=True, comment="规则说明")
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    created_by = Column(Integer, nullable=True, comment="创建人")

    classifications = relationship(
        "RdProjectClassification",
        back_populates="boundary_rule",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_code", name="uq_rd_boundary_rule_code"),
        Index("idx_rd_boundary_rule_tenant", "tenant_id"),
        {"comment": "研发与合同履约成本边界规则"},
    )


class RdProjectClassification(Base, TimestampMixin):
    """研发项目分类与切分时点（ZG-145/160）"""

    __tablename__ = "rd_project_classifications"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    rd_project_id = Column(Integer, nullable=True, comment="关联研发项目ID")
    project_code = Column(String(40), nullable=False, comment="项目编码")
    project_name = Column(String(200), nullable=False, comment="项目名称")
    classification = Column(
        String(30),
        nullable=False,
        comment="PLATFORM_RD|CUSTOMER_CUSTOMIZED",
    )
    order_signed_at = Column(DateTime, nullable=True, comment="取得客户订单时点")
    contract_cutoff_date = Column(Date, nullable=True, comment="合同切分日期")
    linked_sales_order_no = Column(String(64), nullable=True, comment="销售订单号")
    linked_contract_no = Column(String(64), nullable=True, comment="销售合同号")
    boundary_rule_id = Column(
        Integer,
        ForeignKey("rd_contract_boundary_rules.id"),
        nullable=True,
        comment="边界规则ID",
    )
    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE|CUTOFF_APPLIED",
    )
    notes = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, nullable=True, comment="创建人")

    boundary_rule = relationship("RdContractBoundaryRule", back_populates="classifications")
    intercept_logs = relationship("RdBoundaryInterceptLog", back_populates="classification")
    spinoff_approvals = relationship("RdTechSpinoffApproval", back_populates="classification")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_code", name="uq_rd_project_classification_code"
        ),
        Index("idx_rd_proj_class_tenant", "tenant_id"),
        Index("idx_rd_proj_class_type", "classification"),
        {"comment": "研发项目分类与订单切分时点"},
    )


class RdBoundaryInterceptLog(Base, TimestampMixin):
    """越界归集硬拦截日志（不可篡改）"""

    __tablename__ = "rd_boundary_intercept_logs"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    classification_id = Column(
        Integer,
        ForeignKey("rd_project_classifications.id"),
        nullable=False,
        comment="项目分类ID",
    )
    attempt_type = Column(
        String(30),
        nullable=False,
        comment="TIMESHEET|MATERIAL|OUTSOURCING|EXPENSE",
    )
    attempt_at = Column(DateTime, nullable=False, comment="尝试归集时间")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    attempted_account = Column(String(32), nullable=False, comment="尝试归集科目")
    forced_account = Column(String(32), nullable=False, comment="强制路由科目")
    source_ref = Column(String(100), nullable=True, comment="来源单据号")
    description = Column(Text, nullable=True, comment="描述")
    actor_user_id = Column(Integer, nullable=True, comment="操作人")
    is_immutable = Column(Boolean, default=True, nullable=False, comment="不可篡改")
    payload_json = Column(Text, nullable=True, comment="原始请求快照JSON")

    classification = relationship("RdProjectClassification", back_populates="intercept_logs")

    __table_args__ = (
        Index("idx_rd_intercept_tenant", "tenant_id"),
        Index("idx_rd_intercept_class", "classification_id"),
        {"comment": "研发费用越界归集硬拦截日志"},
    )


class RdTechSpinoffApproval(Base, TimestampMixin):
    """共性技术剥离专项审批单"""

    __tablename__ = "rd_tech_spinoff_approvals"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    classification_id = Column(
        Integer,
        ForeignKey("rd_project_classifications.id"),
        nullable=False,
        comment="项目分类ID",
    )
    title = Column(String(200), nullable=False, comment="审批标题")
    technical_review_basis = Column(Text, nullable=False, comment="技术评审依据")
    finance_review_notes = Column(Text, nullable=True, comment="财务复核意见")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="剥离金额")
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        comment="DRAFT|PENDING|APPROVED|REJECTED",
    )
    submitted_by = Column(Integer, nullable=True, comment="提交人")
    approved_by = Column(Integer, nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")

    classification = relationship(
        "RdProjectClassification", back_populates="spinoff_approvals"
    )

    __table_args__ = (
        Index("idx_rd_spinoff_tenant", "tenant_id"),
        Index("idx_rd_spinoff_status", "status"),
        {"comment": "共性技术剥离专项审批"},
    )


class RdTimesheetKeywordRule(Base, TimestampMixin):
    """研发工时非研发活动敏感词规则（ZG-146）"""

    __tablename__ = "rd_timesheet_keyword_rules"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    keyword = Column(String(50), nullable=False, comment="敏感词")
    category = Column(String(40), nullable=False, default="NON_RD", comment="词类")
    target_reclass = Column(
        String(40),
        nullable=False,
        default="CONTRACT_FULFILLMENT",
        comment="CONTRACT_FULFILLMENT|SELLING|ADMIN|MANUFACTURING",
    )
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    is_builtin = Column(Boolean, default=False, nullable=False, comment="是否内置")

    __table_args__ = (
        UniqueConstraint("tenant_id", "keyword", name="uq_rd_ts_keyword"),
        Index("idx_rd_ts_keyword_tenant", "tenant_id"),
        {"comment": "研发工时敏感词规则库"},
    )


class RdTimesheetComplianceCheck(Base, TimestampMixin):
    """研发工时合规扫描与清洗记录（ZG-146）"""

    __tablename__ = "rd_timesheet_compliance_checks"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    timesheet_ref = Column(String(64), nullable=False, comment="工时来源引用")
    employee_name = Column(String(100), nullable=True, comment="员工姓名")
    work_date = Column(Date, nullable=True, comment="工时日期")
    hours = Column(Numeric(10, 2), nullable=False, default=0, comment="工时数")
    description = Column(Text, nullable=True, comment="工时描述")
    hit_keywords = Column(Text, nullable=True, comment="命中关键词JSON")
    original_account = Column(String(32), nullable=False, default="6604", comment="原科目")
    suggested_reclass = Column(String(40), nullable=True, comment="建议重分类")
    status = Column(
        String(20),
        nullable=False,
        default="HIT",
        comment="HIT|CLEANED|RECLASSIFIED|IGNORED",
    )
    v1_snapshot = Column(Text, nullable=True, comment="清洗前快照JSON")
    v2_snapshot = Column(Text, nullable=True, comment="清洗后快照JSON")
    cleaned_at = Column(DateTime, nullable=True, comment="清洗时间")
    cleaned_by = Column(Integer, nullable=True, comment="清洗人")

    __table_args__ = (
        Index("idx_rd_ts_check_tenant", "tenant_id"),
        Index("idx_rd_ts_check_status", "status"),
        {"comment": "研发工时合规检查与清洗"},
    )


class RdExpenseReclassification(Base, TimestampMixin):
    """研发差旅/报销费用重分类（ZG-088/161）"""

    __tablename__ = "rd_expense_reclassifications"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    expense_ref = Column(String(64), nullable=False, comment="报销单号")
    employee_name = Column(String(100), nullable=True, comment="员工姓名")
    expense_date = Column(Date, nullable=True, comment="费用日期")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    expense_type = Column(
        String(30),
        nullable=False,
        default="TRAVEL",
        comment="TRAVEL|REIMBURSEMENT",
    )
    original_account = Column(String(32), nullable=False, comment="原记账科目")
    expense_nature = Column(
        String(40),
        nullable=False,
        comment="PURE_RD|CUSTOMER_DELIVERY|MISMATCH_TO_PROD|MISMATCH_TO_RD",
    )
    suggested_debit_account = Column(String(32), nullable=True, comment="建议借方科目")
    suggested_credit_account = Column(String(32), nullable=True, comment="建议贷方科目")
    journal_suggestion = Column(Text, nullable=True, comment="会计分录建议")
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING|RECLASSIFIED|DISMISSED",
    )
    before_rd_amount = Column(Numeric(14, 2), nullable=True, comment="调整前研发费用")
    after_rd_amount = Column(Numeric(14, 2), nullable=True, comment="调整后研发费用")
    notes = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, nullable=True, comment="创建人")
    processed_by = Column(Integer, nullable=True, comment="处理人")
    processed_at = Column(DateTime, nullable=True, comment="处理时间")

    __table_args__ = (
        Index("idx_rd_exp_reclass_tenant", "tenant_id"),
        Index("idx_rd_exp_reclass_status", "status"),
        {"comment": "研发差旅报销重分类调整"},
    )


class RdAttendanceRecord(Base, TimestampMixin):
    """员工考勤日台账（IPO 考勤-工时交叉硬校验）"""

    __tablename__ = "rd_attendance_records"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="员工用户ID")
    attendance_date = Column(Date, nullable=False, comment="考勤日期")
    employee_name = Column(String(100), nullable=True, comment="员工姓名")
    department_id = Column(Integer, nullable=True, comment="部门ID")
    clock_in_at = Column(DateTime, nullable=True, comment="打卡签到时间")
    clock_out_at = Column(DateTime, nullable=True, comment="打卡签退时间")
    effective_work_hours = Column(
        Numeric(10, 2), nullable=False, default=0, comment="有效在岗工时"
    )
    overtime_hours = Column(
        Numeric(10, 2), nullable=False, default=0, comment="加班工时"
    )
    status = Column(
        String(20),
        nullable=False,
        default="NORMAL",
        comment="NORMAL|LEAVE|HALF_LEAVE|ABSENT|BUSINESS_TRIP|OVERTIME",
    )
    source = Column(
        String(30),
        nullable=False,
        default="MANUAL",
        comment="MANUAL|CSV_IMPORT|FEISHU_SYNC",
    )
    notes = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, nullable=True, comment="录入人")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "attendance_date",
            name="uq_rd_attendance_tenant_user_date",
        ),
        Index("idx_rd_attendance_tenant_date", "tenant_id", "attendance_date"),
        Index("idx_rd_attendance_tenant_user", "tenant_id", "user_id"),
        Index("idx_rd_attendance_tenant_dept", "tenant_id", "department_id"),
        {"comment": "研发费用隔离-考勤日台账"},
    )


class RdTimesheetAttendanceException(Base, TimestampMixin):
    """工时-考勤例外审批留痕（严禁无痕绕过）"""

    __tablename__ = "rd_timesheet_attendance_exceptions"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="填报人用户ID")
    attendance_date = Column(Date, nullable=False, comment="例外对应考勤日期")
    timesheet_ref = Column(String(64), nullable=True, comment="关联工时引用")
    rd_project_id = Column(Integer, nullable=True, comment="关联研发项目ID")
    exception_type = Column(
        String(40),
        nullable=False,
        default="OTHER",
        comment="ON_SITE|FORGOT_CLOCK|BUSINESS_TRIP|OTHER",
    )
    reason = Column(Text, nullable=False, comment="例外原因")
    requested_hours = Column(
        Numeric(10, 2), nullable=True, comment="拟放行研发工时"
    )
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        comment="PENDING|APPROVED|REJECTED",
    )
    requested_by = Column(Integer, nullable=False, comment="申请人")
    approved_by = Column(Integer, nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
    approval_notes = Column(Text, nullable=True, comment="审批意见")

    __table_args__ = (
        Index("idx_rd_ts_att_exc_tenant", "tenant_id"),
        Index("idx_rd_ts_att_exc_status", "tenant_id", "status"),
        Index(
            "idx_rd_ts_att_exc_user_date",
            "tenant_id",
            "user_id",
            "attendance_date",
        ),
        {"comment": "研发工时-考勤例外审批留痕"},
    )


__all__ = [
    "RdContractBoundaryRule",
    "RdProjectClassification",
    "RdBoundaryInterceptLog",
    "RdTechSpinoffApproval",
    "RdTimesheetKeywordRule",
    "RdTimesheetComplianceCheck",
    "RdExpenseReclassification",
    "RdAttendanceRecord",
    "RdTimesheetAttendanceException",
]
