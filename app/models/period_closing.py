# -*- coding: utf-8 -*-
"""月度财务关账：会计期间、自检清单、审计日志、总账凭证与跨期红冲。"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Text,
    Date,
    DateTime,
    Boolean,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from app.models.base import Base, TimestampMixin


class AccountingPeriod(Base, TimestampMixin):
    """租户会计期间（如 2026-12）。"""

    __tablename__ = "accounting_periods"
    __table_args__ = (
        UniqueConstraint("tenant_id", "period", name="uq_accounting_period"),
        Index("ix_accounting_periods_tenant_status", "tenant_id", "status"),
        {"comment": "会计期间与关账状态"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="OPEN/CLOSING_CHECK/CLOSED/REOPENED",
    )
    start_date = Column(Date, nullable=False, comment="期间开始日")
    end_date = Column(Date, nullable=False, comment="期间结束日")
    closed_at = Column(DateTime, comment="关账时间")
    closed_by = Column(Integer, ForeignKey("users.id"), comment="关账人")
    reopen_reason = Column(String(600), comment="最近一次反关账原因")
    reopen_approver_id = Column(Integer, ForeignKey("users.id"), comment="反关账审批人")
    reopen_approved_at = Column(DateTime, comment="反关账审批时间")
    force_close_note = Column(String(600), comment="强制关账审批意见")
    revision = Column(Integer, nullable=False, default=0, comment="乐观锁版本")


class PeriodClosingChecklistItem(Base, TimestampMixin):
    """关账前截止性自检项。"""

    __tablename__ = "period_closing_checklist_items"
    __table_args__ = (
        Index("ix_pc_checklist_period", "tenant_id", "period_id"),
        {"comment": "关账截止性自检清单"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period_id = Column(
        Integer, ForeignKey("accounting_periods.id"), nullable=False, comment="会计期间ID"
    )
    category = Column(String(64), nullable=False, comment="检查类别")
    title = Column(String(200), nullable=False, comment="检查项标题")
    severity = Column(
        String(16), nullable=False, default="WARNING", comment="BLOCKER/WARNING/INFO"
    )
    status = Column(
        String(16), nullable=False, default="OPEN", comment="OPEN/PASSED/WAIVED"
    )
    ref_type = Column(String(64), comment="关联单据类型")
    ref_id = Column(Integer, comment="关联单据ID")
    ref_no = Column(String(64), comment="关联单据号")
    detail = Column(Text, comment="明细说明")
    count = Column(Integer, nullable=False, default=0, comment="命中数量")


class PeriodClosingAuditLog(Base, TimestampMixin):
    """不可篡改的关账审计日志（仅追加）。"""

    __tablename__ = "period_closing_audit_logs"
    __table_args__ = (
        Index("ix_pc_audit_period", "tenant_id", "period_id", "created_at"),
        UniqueConstraint("tenant_id", "request_id", name="uq_pc_audit_request"),
        {"comment": "关账审计日志"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period_id = Column(
        Integer, ForeignKey("accounting_periods.id"), nullable=False, comment="会计期间ID"
    )
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="操作人")
    action = Column(String(48), nullable=False, comment="动作")
    from_status = Column(String(24), comment="原状态")
    to_status = Column(String(24), comment="新状态")
    reason = Column(String(600), nullable=False, default="", comment="原因/意见")
    request_id = Column(String(36), nullable=False, comment="幂等请求ID")
    payload_digest = Column(String(64), nullable=False, default="", comment="内容摘要")
    approver_id = Column(Integer, ForeignKey("users.id"), comment="审批人")
    approved_at = Column(DateTime, comment="审批时间")


class GlVoucher(Base, TimestampMixin):
    """期间总账凭证头。"""

    __tablename__ = "gl_vouchers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "voucher_no", name="uq_gl_voucher_no"),
        Index("ix_gl_vouchers_period", "tenant_id", "period_id"),
        {"comment": "总账凭证头"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    period_id = Column(
        Integer, ForeignKey("accounting_periods.id"), nullable=False, comment="会计期间ID"
    )
    voucher_no = Column(String(32), nullable=False, comment="凭证号")
    voucher_date = Column(Date, nullable=False, comment="凭证日期")
    source_type = Column(String(48), nullable=False, comment="来源类型")
    summary = Column(String(200), nullable=False, default="", comment="摘要")
    total_debit = Column(Numeric(14, 2), nullable=False, default=0, comment="借方合计")
    total_credit = Column(Numeric(14, 2), nullable=False, default=0, comment="贷方合计")
    is_balanced = Column(Boolean, nullable=False, default=True, comment="是否借贷平衡")
    is_adjustment = Column(Boolean, nullable=False, default=False, comment="是否跨期调整")
    export_format = Column(String(24), comment="最近导出格式")


class GlVoucherLine(Base, TimestampMixin):
    """总账凭证分录行。"""

    __tablename__ = "gl_voucher_lines"
    __table_args__ = (
        Index("ix_gl_voucher_lines_voucher", "voucher_id"),
        {"comment": "总账凭证分录行"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    voucher_id = Column(
        Integer, ForeignKey("gl_vouchers.id"), nullable=False, comment="凭证头ID"
    )
    line_no = Column(Integer, nullable=False, comment="行号")
    account_code = Column(String(32), nullable=False, comment="科目代码")
    account_name = Column(String(100), nullable=False, comment="科目名称")
    summary = Column(String(200), nullable=False, default="", comment="摘要")
    debit = Column(Numeric(14, 2), nullable=False, default=0, comment="借方")
    credit = Column(Numeric(14, 2), nullable=False, default=0, comment="贷方")
    project_code = Column(String(32), comment="辅助核算-项目号")
    customer_name = Column(String(100), comment="辅助核算-客户")
    supplier_name = Column(String(100), comment="辅助核算-供应商")


class PeriodAdjustmentEntry(Base, TimestampMixin):
    """跨期红冲/调整凭证（在当前开放期间处理已关闭期间事项）。"""

    __tablename__ = "period_adjustment_entries"
    __table_args__ = (
        Index("ix_pc_adj_tenant_period", "tenant_id", "open_period_id"),
        {"comment": "跨期红冲调整凭证"},
    )

    id = Column(Integer, primary_key=True, comment="主键ID")
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    closed_period_id = Column(
        Integer, ForeignKey("accounting_periods.id"), nullable=False, comment="原关闭期间"
    )
    open_period_id = Column(
        Integer, ForeignKey("accounting_periods.id"), nullable=False, comment="当前开放期间"
    )
    voucher_id = Column(Integer, ForeignKey("gl_vouchers.id"), comment="关联凭证")
    adjustment_type = Column(
        String(32), nullable=False, default="RED_REVERSAL", comment="调整类型"
    )
    reason = Column(String(600), nullable=False, comment="调整原因")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="创建人")
    detail = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        comment="明细 JSON",
    )
