# -*- coding: utf-8 -*-
"""ITGC 运维审计台账与集团合并抵消工作底稿（ZG-047/089/099~113/130~137）。"""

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
from sqlalchemy.dialects.mysql import LONGTEXT

from app.models.base import Base, TimestampMixin


class ItgcChangeRequest(Base, TimestampMixin):
    """程序变更管理（Change Management，IT 变更台账）。"""

    __tablename__ = "itgc_change_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "change_no", name="uq_itgc_change_no"),
        Index("ix_itgc_change_tenant_status", "tenant_id", "status"),
        {"comment": "ITGC 程序变更单"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    change_no = Column(String(32), nullable=False, comment="变更单号")
    title = Column(String(200), nullable=False, comment="变更标题")
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="需求提出人")
    developer_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="开发人")
    tester_id = Column(Integer, ForeignKey("users.id"), comment="测试人")
    deployer_id = Column(Integer, ForeignKey("users.id"), comment="上线审批人/发布人")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/IN_DEV/TESTING/APPROVED/DEPLOYED/ROLLED_BACK",
    )
    requested_at = Column(DateTime, comment="需求提出时间")
    deployed_at = Column(DateTime, comment="上线时间")
    rollback_plan = Column(Text, comment="回滚方案")
    test_evidence_path = Column(String(500), comment="测试验证记录路径")
    test_evidence_summary = Column(String(600), comment="测试验证摘要")
    remark = Column(String(600), comment="备注")


class ItgcBackupDrill(Base, TimestampMixin):
    """数据备份与恢复演练台账。"""

    __tablename__ = "itgc_backup_drills"
    __table_args__ = (
        Index("ix_itgc_backup_tenant_obj", "tenant_id", "backup_object"),
        {"comment": "ITGC 备份与恢复演练"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    backup_object = Column(String(120), nullable=False, comment="备份对象")
    backup_cycle = Column(
        String(32), nullable=False, default="DAILY", comment="备份周期 DAILY/WEEKLY/MONTHLY"
    )
    last_backup_status = Column(
        String(24), nullable=False, default="UNKNOWN", comment="最近备份状态 OK/FAILED/UNKNOWN"
    )
    last_backup_at = Column(DateTime, comment="最近备份时间")
    last_drill_at = Column(Date, comment="最近恢复演练日期")
    next_drill_due = Column(Date, comment="下次演练到期日")
    rto_hours = Column(Numeric(10, 2), comment="RTO 结果（小时）")
    rpo_hours = Column(Numeric(10, 2), comment="RPO 结果（小时）")
    evidence_path = Column(String(500), comment="演练截图/证据路径")
    signer_id = Column(Integer, ForeignKey("users.id"), comment="签字人")
    alert_status = Column(
        String(16), nullable=False, default="GREEN", comment="GREEN/YELLOW/RED 超期告警"
    )
    remark = Column(String(600), comment="备注")


class ItgcPrivilegedOp(Base, TimestampMixin):
    """数据修改/后台运维特权操作审批。"""

    __tablename__ = "itgc_privileged_ops"
    __table_args__ = (
        UniqueConstraint("tenant_id", "ticket_no", name="uq_itgc_priv_ticket"),
        Index("ix_itgc_priv_tenant_status", "tenant_id", "status"),
        {"comment": "ITGC 特权操作审批"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    ticket_no = Column(String(32), nullable=False, comment="工单号")
    target_system = Column(String(120), nullable=False, comment="目标系统/库表")
    operation_summary = Column(String(600), nullable=False, comment="操作摘要")
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="申请人")
    approver_id = Column(Integer, ForeignKey("users.id"), comment="审批人")
    reviewer_id = Column(Integer, ForeignKey("users.id"), comment="复核人")
    status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="PENDING/APPROVED/EXECUTED/REJECTED",
    )
    before_snapshot = Column(
        Text().with_variant(LONGTEXT(), "mysql"), comment="修改前快照摘要"
    )
    after_snapshot = Column(
        Text().with_variant(LONGTEXT(), "mysql"), comment="修改后快照摘要"
    )
    approved_at = Column(DateTime, comment="审批时间")
    executed_at = Column(DateTime, comment="执行时间")
    reviewed_at = Column(DateTime, comment="复核时间")


class ItgcControlAssessment(Base, TimestampMixin):
    """ITGC IT-01~IT-15 控制点季度自评。"""

    __tablename__ = "itgc_control_assessments"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "control_code", name="uq_itgc_control_period"
        ),
        Index("ix_itgc_control_tenant_period", "tenant_id", "period"),
        {"comment": "ITGC 控制点自评矩阵"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="评估季度 YYYY-QN 或 YYYY-MM")
    control_code = Column(String(8), nullable=False, comment="控制点编码 IT-01~IT-15")
    control_name = Column(String(200), nullable=False, comment="控制点名称")
    effectiveness = Column(
        String(24),
        nullable=False,
        default="NOT_TESTED",
        comment="EFFECTIVE/DEFICIENT/NOT_TESTED",
    )
    defect_no = Column(String(32), comment="缺陷编号")
    remediation_status = Column(
        String(24),
        nullable=False,
        default="N_A",
        comment="OPEN/IN_PROGRESS/CLOSED/N_A",
    )
    assessed_by = Column(Integer, ForeignKey("users.id"), comment="评估人")
    assessed_at = Column(DateTime, comment="评估时间")
    evidence_path = Column(String(500), comment="证据路径")
    remark = Column(String(600), comment="备注")


class InventoryGlReconciliation(Base, TimestampMixin):
    """业财存货对账工作台（ZG-047）。"""

    __tablename__ = "inventory_gl_reconciliations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "entity_code", name="uq_inv_gl_recon_period_entity"
        ),
        Index("ix_inv_gl_recon_tenant_period", "tenant_id", "period"),
        {"comment": "存货业财对账工作底稿"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    entity_code = Column(String(32), nullable=False, comment="核算主体编码")
    entity_name = Column(String(120), nullable=False, comment="核算主体名称")
    pms_balance = Column(Numeric(14, 2), nullable=False, default=0, comment="业务存货余额")
    gl_1403 = Column(Numeric(14, 2), nullable=False, default=0, comment="总账1403余额")
    gl_1405 = Column(Numeric(14, 2), nullable=False, default=0, comment="总账1405余额")
    gl_1406 = Column(Numeric(14, 2), nullable=False, default=0, comment="总账1406余额")
    gl_total = Column(Numeric(14, 2), nullable=False, default=0, comment="总账合计")
    difference_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="差异额")
    diff_provisional = Column(
        Numeric(14, 2), nullable=False, default=0, comment="暂估未回冲"
    )
    diff_in_transit = Column(Numeric(14, 2), nullable=False, default=0, comment="在途物资")
    diff_goods_issued = Column(
        Numeric(14, 2), nullable=False, default=0, comment="发出商品未结转"
    )
    diff_stocktake_loss = Column(
        Numeric(14, 2), nullable=False, default=0, comment="盘亏未入账"
    )
    diff_other = Column(Numeric(14, 2), nullable=False, default=0, comment="其他差异")
    status = Column(
        String(24), nullable=False, default="OPEN", comment="OPEN/ADJUSTED/LOCKED"
    )
    prepared_by = Column(Integer, ForeignKey("users.id"), comment="制表人")
    reviewed_by = Column(Integer, ForeignKey("users.id"), comment="复核人")
    remark = Column(String(600), comment="备注")


class FxBankReconciliation(Base, TimestampMixin):
    """外币期末折算与银行函证差异台账（ZG-089）。"""

    __tablename__ = "fx_bank_reconciliations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "period",
            "entity_code",
            "currency",
            "bank_account",
            name="uq_fx_bank_recon",
        ),
        Index("ix_fx_bank_recon_tenant_period", "tenant_id", "period"),
        {"comment": "外币折算与银行回函差异台账"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    entity_code = Column(String(32), nullable=False, comment="主体编码（含博纳香港等）")
    entity_name = Column(String(120), nullable=False, comment="主体名称")
    currency = Column(String(8), nullable=False, comment="币种 HKD/USD/EUR")
    bank_account = Column(String(64), nullable=False, comment="银行账号/账户标识")
    book_fx_balance = Column(Numeric(14, 2), nullable=False, default=0, comment="账面原币余额")
    closing_rate = Column(Numeric(18, 8), nullable=False, default=0, comment="期末中间价")
    expected_cny = Column(Numeric(14, 2), nullable=False, default=0, comment="应折算本位币")
    book_cny = Column(Numeric(14, 2), nullable=False, default=0, comment="账面本位币")
    fx_gain_loss_adj = Column(
        Numeric(14, 2), nullable=False, default=0, comment="汇兑损益调整额"
    )
    bank_confirm_balance = Column(
        Numeric(14, 2), nullable=False, default=0, comment="银行对账单/回函余额"
    )
    bank_diff = Column(Numeric(14, 2), nullable=False, default=0, comment="银行差异")
    adjust_status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/ADJUSTED/CONFIRMED",
    )
    prepared_by = Column(Integer, ForeignKey("users.id"), comment="制表人")
    reviewed_by = Column(Integer, ForeignKey("users.id"), comment="复核人")
    remark = Column(String(600), comment="备注")


class GroupConsolidationElimination(Base, TimestampMixin):
    """集团合并抵消工作底稿（ZG-130~137 / EQ-01~EQ-08 抵消部分）。"""

    __tablename__ = "group_consolidation_eliminations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "elim_no", name="uq_group_elim_no"
        ),
        Index("ix_group_elim_tenant_period", "tenant_id", "period"),
        {"comment": "集团合并抵消工作底稿"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    elim_no = Column(String(32), nullable=False, comment="抵消分录号")
    elim_type = Column(
        String(48),
        nullable=False,
        comment="AR_AP/SALES_PURCHASE/INV_UNREALIZED/FA_UNREALIZED/EQUITY",
    )
    description = Column(String(400), nullable=False, default="", comment="摘要")
    debit_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="借方合计")
    credit_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="贷方合计")
    is_balanced = Column(Boolean, nullable=False, default=False, comment="借贷是否平衡")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="DRAFT/POSTED/LOCKED",
    )
    lines_json = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        comment="分录明细 JSON",
    )
    prepared_by = Column(Integer, ForeignKey("users.id"), comment="制表人")
    posted_by = Column(Integer, ForeignKey("users.id"), comment="过账人")
    posted_at = Column(DateTime, comment="过账时间")
    locked_at = Column(DateTime, comment="锁稿时间")


class FinancialReportChecklist(Base, TimestampMixin):
    """财务报告编制与复核清单 EQ-01~EQ-08。"""

    __tablename__ = "financial_report_checklists"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", "item_code", name="uq_fin_report_checklist"
        ),
        Index("ix_fin_report_checklist_period", "tenant_id", "period"),
        {"comment": "财务报告编制复核清单"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    item_code = Column(String(8), nullable=False, comment="EQ-01~EQ-08")
    item_name = Column(String(200), nullable=False, comment="检查项名称")
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/PREPARED/MANAGER_SIGNED/CFO_SIGNED",
    )
    preparer_id = Column(Integer, ForeignKey("users.id"), comment="制表人")
    preparer_signed_at = Column(DateTime, comment="制表人签字时间")
    finance_manager_id = Column(Integer, ForeignKey("users.id"), comment="财务经理")
    manager_signed_at = Column(DateTime, comment="财务经理签字时间")
    cfo_id = Column(Integer, ForeignKey("users.id"), comment="CFO")
    cfo_signed_at = Column(DateTime, comment="CFO签字时间")
    evidence_path = Column(String(500), comment="底稿/证据路径")
    remark = Column(String(600), comment="备注")
