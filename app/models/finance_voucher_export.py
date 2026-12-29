# -*- coding: utf-8 -*-
"""标准财务凭证导出：科目映射与导出批次审计。"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Index,
)

from app.models.base import Base, TimestampMixin


class FinanceAccountMapping(Base, TimestampMixin):
    """租户科目映射（中国企业会计准则默认值可覆盖）。"""

    __tablename__ = "finance_account_mappings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "mapping_key", name="uq_finance_account_mapping_key"
        ),
        Index("ix_finance_account_mappings_tenant", "tenant_id"),
        {"comment": "财务凭证科目映射"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    mapping_key = Column(
        String(64),
        nullable=False,
        comment="业务键 material/labor/cogs/after_sales/rd/... ",
    )
    account_code = Column(String(32), nullable=False, comment="科目编码")
    account_name = Column(String(100), nullable=False, comment="科目名称")
    account_side = Column(
        String(10), nullable=False, default="both", comment="debit/credit/both"
    )
    category = Column(
        String(40),
        nullable=False,
        default="project",
        comment="project/period_expense/rd/allocation/balance_sheet",
    )
    is_post_acceptance = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="终验后费用口径（禁止冲减主营业务成本）",
    )
    description = Column(String(300), comment="字段说明")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")


class FinanceVoucherExportBatch(Base, TimestampMixin):
    """凭证导出批次审计。"""

    __tablename__ = "finance_voucher_export_batches"
    __table_args__ = (
        Index("ix_fve_batches_tenant_period", "tenant_id", "period"),
        {"comment": "财务凭证导出批次审计"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    batch_no = Column(String(40), nullable=False, comment="导出批次号")
    period = Column(String(7), nullable=False, comment="会计期间 YYYY-MM")
    project_id = Column(Integer, comment="可选项目过滤")
    allocation_scheme = Column(
        String(40), comment="STANDARD_SCIENTIFIC / SIMPLE_REVENUE"
    )
    export_format = Column(
        String(20),
        nullable=False,
        comment="kingdee / yonyou / generic",
    )
    file_name = Column(String(200), comment="文件名")
    voucher_count = Column(Integer, nullable=False, default=0, comment="凭证张数")
    line_count = Column(Integer, nullable=False, default=0, comment="分录行数")
    total_debit = Column(Numeric(14, 2), nullable=False, default=0, comment="借方合计")
    total_credit = Column(Numeric(14, 2), nullable=False, default=0, comment="贷方合计")
    is_balanced = Column(Boolean, nullable=False, default=True, comment="是否借贷平衡")
    status = Column(
        String(20), nullable=False, default="SUCCESS", comment="SUCCESS/BLOCKED/FAILED"
    )
    error_detail = Column(Text, comment="拦截/失败明细")
    created_by = Column(Integer, ForeignKey("users.id"), comment="导出人")
    exported_at = Column(DateTime, comment="导出时间")


class FinanceVoucherExportSettings(Base, TimestampMixin):
    """凭证导出模块启停（默认关闭）。"""

    __tablename__ = "finance_voucher_export_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_finance_voucher_export_settings"),
        {"comment": "财务凭证导出启停配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    enabled = Column(Boolean, nullable=False, default=False, comment="总开关")
    default_format = Column(
        String(20), nullable=False, default="generic", comment="默认导出格式"
    )
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")
