# -*- coding: utf-8 -*-
"""ERP 只读连接器配置、主数据映射与清洗流水线台账。"""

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

from app.models.base import Base, TimestampMixin
from app.models.encrypted_types import EncryptedString


class ErpConnectorConfig(Base, TimestampMixin):
    """租户 ERP 只读数据源配置（凭证字段加密落库）。"""

    __tablename__ = "erp_connector_configs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "connector_code", name="uq_erp_connector_tenant_code"
        ),
        Index("ix_erp_connector_configs_tenant", "tenant_id"),
        Index("ix_erp_connector_configs_type", "tenant_id", "connector_type"),
        {"comment": "ERP 只读连接器配置"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    connector_code = Column(String(64), nullable=False, comment="连接器编码")
    connector_name = Column(String(120), nullable=False, comment="连接器名称")
    connector_type = Column(
        String(32),
        nullable=False,
        comment="KINGDEE_CLOUD/YONYOU_U9/YONYOU_NC/GENERIC_CSV",
    )
    base_url = Column(String(500), comment="API 基址（可空，离线模式可不填）")
    app_key = Column(String(200), comment="AppKey / 账号（非敏感）")
    app_secret = Column(EncryptedString(500), comment="AppSecret（加密落库）")
    access_token = Column(EncryptedString(800), comment="访问令牌（加密落库）")
    acct_id = Column(String(100), comment="账套/组织 ID")
    connection_mode = Column(
        String(20),
        nullable=False,
        default="OFFLINE",
        comment="ONLINE/OFFLINE",
    )
    enabled = Column(Boolean, nullable=False, default=True, comment="是否启用")
    last_tested_at = Column(DateTime, comment="最近连接测试时间")
    last_test_ok = Column(Boolean, comment="最近连接测试是否成功")
    last_test_message = Column(String(500), comment="最近连接测试消息")
    remark = Column(String(500), comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")


class ErpMasterMapping(Base, TimestampMixin):
    """ERP 编码 ↔ PMS 内部口径主数据映射。"""

    __tablename__ = "erp_master_mappings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "mapping_type",
            "erp_code",
            name="uq_erp_master_mapping_code",
        ),
        Index("ix_erp_master_mappings_tenant", "tenant_id"),
        Index(
            "ix_erp_master_mappings_type",
            "tenant_id",
            "mapping_type",
            "is_active",
        ),
        {"comment": "ERP 主数据与科目映射"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    mapping_type = Column(
        String(32),
        nullable=False,
        comment="ACCOUNT_SUBJECT/CUSTOMER/SUPPLIER/MATERIAL/PROJECT",
    )
    erp_code = Column(String(100), nullable=False, comment="ERP 侧编码")
    erp_name = Column(String(200), comment="ERP 侧名称")
    pms_code = Column(String(100), nullable=False, comment="PMS 内部编码")
    pms_name = Column(String(200), comment="PMS 内部名称")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否启用")
    remark = Column(String(500), comment="备注")
    updated_by = Column(Integer, ForeignKey("users.id"), comment="最后修改人")


class ErpSyncBatch(Base, TimestampMixin):
    """ERP 同步/导入清洗批次。"""

    __tablename__ = "erp_sync_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "batch_no", name="uq_erp_sync_batch_no"),
        Index("ix_erp_sync_batches_tenant", "tenant_id"),
        Index("ix_erp_sync_batches_status", "tenant_id", "status"),
        Index("ix_erp_sync_batches_created", "tenant_id", "created_at"),
        {"comment": "ERP 同步清洗批次"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    batch_no = Column(String(40), nullable=False, comment="批次号")
    connector_id = Column(
        Integer, ForeignKey("erp_connector_configs.id"), comment="连接器配置ID"
    )
    connector_type = Column(String(32), nullable=False, comment="连接器类型快照")
    document_type = Column(
        String(32),
        nullable=False,
        comment="VOUCHER/INVENTORY_MOVEMENT/SALES_INVOICE/BANK_RECEIPT",
    )
    source_mode = Column(
        String(20),
        nullable=False,
        default="MANUAL_IMPORT",
        comment="ONLINE_PULL/MANUAL_IMPORT/RERUN",
    )
    accounting_period = Column(String(7), comment="声明会计期间 YYYY-MM")
    status = Column(
        String(20),
        nullable=False,
        default="RUNNING",
        comment="RUNNING/SUCCESS/PARTIAL/FAILED",
    )
    total_count = Column(Integer, nullable=False, default=0, comment="输入条数")
    cleaned_count = Column(Integer, nullable=False, default=0, comment="清洗通过条数")
    error_count = Column(Integer, nullable=False, default=0, comment="拦截条数")
    duplicate_count = Column(Integer, nullable=False, default=0, comment="幂等跳过条数")
    pass_rate = Column(Numeric(7, 4), nullable=False, default=0, comment="通过率 0-1")
    started_at = Column(DateTime, comment="开始时间")
    finished_at = Column(DateTime, comment="结束时间")
    error_summary = Column(Text, comment="批次级错误摘要")
    created_by = Column(Integer, ForeignKey("users.id"), comment="发起人")


class ErpCleanedRecord(Base, TimestampMixin):
    """清洗通过后的标准化业务单据。"""

    __tablename__ = "erp_cleaned_records"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "source_hash",
            name="uq_erp_cleaned_source_hash",
        ),
        Index("ix_erp_cleaned_records_tenant", "tenant_id"),
        Index("ix_erp_cleaned_records_batch", "tenant_id", "batch_id"),
        Index(
            "ix_erp_cleaned_records_doc",
            "tenant_id",
            "document_type",
            "document_no",
        ),
        {"comment": "ERP 清洗后标准记录"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    batch_id = Column(
        Integer,
        ForeignKey("erp_sync_batches.id"),
        nullable=False,
        comment="所属批次ID",
    )
    connector_type = Column(String(32), nullable=False, comment="连接器类型")
    document_type = Column(String(32), nullable=False, comment="单据类型")
    document_no = Column(String(100), nullable=False, comment="单据号")
    document_date = Column(Date, nullable=False, comment="单据日期")
    accounting_period = Column(String(7), comment="会计期间 YYYY-MM")
    entity_code = Column(String(100), comment="主体/核算组织编码")
    entity_name = Column(String(200), comment="主体名称")
    counterparty_code = Column(String(100), comment="往来方编码")
    counterparty_name = Column(String(200), comment="往来方名称")
    account_code = Column(String(64), comment="ERP 科目编码")
    account_name = Column(String(200), comment="ERP 科目名称")
    pms_account_code = Column(String(64), comment="映射后 PMS 科目编码")
    project_code = Column(String(64), comment="ERP 项目编码")
    pms_project_code = Column(String(64), comment="映射后 PMS 项目编码")
    material_code = Column(String(64), comment="物料编码")
    currency = Column(String(10), nullable=False, default="CNY", comment="币种")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    debit_amount = Column(Numeric(14, 2), comment="借方金额")
    credit_amount = Column(Numeric(14, 2), comment="贷方金额")
    quantity = Column(Numeric(14, 4), comment="数量")
    source_hash = Column(
        String(64), nullable=False, comment="租户+来源+单号哈希（幂等键）"
    )
    raw_payload_json = Column(Text, comment="原始行 JSON")
    normalized_json = Column(Text, comment="标准化字段 JSON")


class ErpCleaningError(Base, TimestampMixin):
    """清洗拦截的脏数据明细（死信）。"""

    __tablename__ = "erp_cleaning_errors"
    __table_args__ = (
        Index("ix_erp_cleaning_errors_tenant", "tenant_id"),
        Index("ix_erp_cleaning_errors_batch", "tenant_id", "batch_id"),
        Index(
            "ix_erp_cleaning_errors_code",
            "tenant_id",
            "error_code",
        ),
        {"comment": "ERP 清洗脏数据明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, index=True, comment="租户ID"
    )
    batch_id = Column(
        Integer,
        ForeignKey("erp_sync_batches.id"),
        nullable=False,
        comment="所属批次ID",
    )
    row_no = Column(Integer, nullable=False, default=0, comment="源文件行号")
    document_type = Column(String(32), comment="单据类型")
    document_no = Column(String(100), comment="单据号（可空）")
    error_code = Column(
        String(40),
        nullable=False,
        comment=(
            "MISSING_REQUIRED_FIELD/INVALID_AMOUNT/DUPLICATE_RECORD/"
            "UNMAPPED_SUBJECT/CROSS_PERIOD_ANOMALY"
        ),
    )
    error_message = Column(String(500), nullable=False, comment="错误说明")
    field_name = Column(String(64), comment="问题字段")
    raw_payload_json = Column(Text, comment="原始行 JSON")
    resolved = Column(Boolean, nullable=False, default=False, comment="是否已整改")
    resolved_at = Column(DateTime, comment="整改时间")
    resolved_by = Column(Integer, ForeignKey("users.id"), comment="整改人")
