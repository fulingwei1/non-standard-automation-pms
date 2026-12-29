# -*- coding: utf-8 -*-
"""固定资产全生命周期 + 样机用途转换闭环模型（北交所 IPO ZG-019/050/051/081/082/085~087/148）。

独立表空间（fal_*），仅通过可选外键挂接用户；最小化改动公共共享文件。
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
from sqlalchemy.dialects.mysql import LONGTEXT

from app.models.base import Base, TimestampMixin


class FixedAssetPolicy(Base, TimestampMixin):
    """集团统一资产类别与折旧政策主表（ZG-050/051/087）。"""

    __tablename__ = "fal_fixed_asset_policies"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "asset_category", name="uq_fal_policy_category"
        ),
        Index("ix_fal_policy_tenant", "tenant_id"),
        {"comment": "固定资产折旧政策"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    policy_code = Column(String(40), nullable=False, comment="政策编码")
    asset_category = Column(
        String(80), nullable=False, comment="资产类别（集团统一）"
    )
    useful_life_years = Column(Integer, nullable=False, comment="统一折旧年限（年）")
    residual_rate = Column(
        Numeric(8, 4), nullable=False, default=0, comment="统一残值率"
    )
    depreciation_method = Column(
        String(32),
        nullable=False,
        default="STRAIGHT_LINE",
        comment="折旧方法: STRAIGHT_LINE",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class FixedAsset(Base, TimestampMixin):
    """固定资产卡片全生命周期台账（ZG-085/086/087）。"""

    __tablename__ = "fal_fixed_assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_code", name="uq_fal_asset_code"),
        Index("ix_fal_asset_status", "tenant_id", "status"),
        Index("ix_fal_asset_company", "tenant_id", "company_entity"),
        Index("ix_fal_asset_category", "tenant_id", "asset_category"),
        {"comment": "固定资产卡片"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    asset_code = Column(String(40), nullable=False, comment="唯一资产编码")
    qr_code = Column(String(80), nullable=False, comment="二维码标识")
    asset_name = Column(String(200), nullable=False, comment="资产名称")
    asset_category = Column(String(80), nullable=False, comment="资产类别")
    company_entity = Column(
        String(100), nullable=False, comment="主体公司（如新金玖/自动化/电子）"
    )
    policy_id = Column(
        Integer,
        ForeignKey("fal_fixed_asset_policies.id"),
        nullable=True,
        comment="继承的集团折旧政策ID",
    )
    useful_life_years = Column(Integer, nullable=False, comment="实际折旧年限")
    residual_rate = Column(Numeric(8, 4), nullable=False, comment="实际残值率")
    depreciation_method = Column(
        String(32), nullable=False, default="STRAIGHT_LINE", comment="折旧方法"
    )
    policy_deviation = Column(
        Boolean, nullable=False, default=False, comment="是否偏离集团政策"
    )
    deviation_approved = Column(
        Boolean, nullable=False, default=False, comment="偏离政策是否已审批"
    )
    acceptance_no = Column(String(80), nullable=True, comment="购置验收单号")
    acceptance_attachment_url = Column(
        String(500), nullable=False, comment="验收附件路径（ZG-085必传门禁）"
    )
    custodian = Column(String(100), nullable=True, comment="保管人")
    location = Column(String(200), nullable=True, comment="存放地点")
    original_cost = Column(Numeric(14, 2), nullable=False, comment="原值")
    accumulated_depreciation = Column(
        Numeric(14, 2), nullable=False, default=0, comment="累计折旧"
    )
    impairment_provision = Column(
        Numeric(14, 2), nullable=False, default=0, comment="减值准备"
    )
    net_book_value = Column(Numeric(14, 2), nullable=False, comment="净值")
    status = Column(
        String(24),
        nullable=False,
        default="IN_USE",
        comment="状态: IN_USE/IDLE/PENDING_SCRAP/DISPOSED",
    )
    acquire_date = Column(Date, nullable=False, comment="购置/转固日期")
    idle_since = Column(Date, nullable=True, comment="开始闲置日期")
    impairment_tested_at = Column(Date, nullable=True, comment="最近减值测试日")
    source_type = Column(
        String(40),
        nullable=True,
        default="PURCHASE",
        comment="来源: PURCHASE/PROTOTYPE/INVENTORY",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    is_active = Column(Boolean, nullable=False, default=True, comment="是否有效")


class FixedAssetDepreciationRun(Base, TimestampMixin):
    """月度折旧计提批次。"""

    __tablename__ = "fal_fixed_asset_depreciation_runs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "period", name="uq_fal_depr_run_period"
        ),
        Index("ix_fal_depr_run_status", "tenant_id", "status"),
        {"comment": "固定资产月度折旧批次"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    run_no = Column(String(40), nullable=False, comment="批次编号")
    period = Column(String(7), nullable=False, comment="折旧所属月 YYYY-MM")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/POSTED",
    )
    total_amount = Column(Numeric(14, 2), nullable=False, default=0, comment="本月折旧合计")
    asset_count = Column(Integer, nullable=False, default=0, comment="计提资产数")
    journal_draft = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=True,
        comment="会计凭证草稿 JSON",
    )
    posted_at = Column(DateTime, nullable=True, comment="过账时间")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class FixedAssetDepreciationLine(Base, TimestampMixin):
    """月度折旧明细行。"""

    __tablename__ = "fal_fixed_asset_depreciation_lines"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "asset_id", name="uq_fal_depr_line_asset"
        ),
        Index("ix_fal_depr_line_run", "tenant_id", "run_id"),
        {"comment": "固定资产月度折旧明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    run_id = Column(
        Integer,
        ForeignKey("fal_fixed_asset_depreciation_runs.id"),
        nullable=False,
        comment="批次ID",
    )
    asset_id = Column(
        Integer, ForeignKey("fal_fixed_assets.id"), nullable=False, comment="资产ID"
    )
    asset_code = Column(String(40), nullable=False, comment="资产编码快照")
    amount = Column(Numeric(14, 2), nullable=False, comment="本月折旧额")
    opening_nbv = Column(Numeric(14, 2), nullable=False, comment="期初净值")
    closing_nbv = Column(Numeric(14, 2), nullable=False, comment="期末净值")


class FixedAssetInventory(Base, TimestampMixin):
    """固定资产盘点单（ZG-086）。"""

    __tablename__ = "fal_fixed_asset_inventories"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "inventory_no", name="uq_fal_inventory_no"
        ),
        Index("ix_fal_inventory_status", "tenant_id", "status"),
        {"comment": "固定资产盘点单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    inventory_no = Column(String(40), nullable=False, comment="盘点单号")
    title = Column(String(200), nullable=False, comment="盘点标题")
    inventory_date = Column(Date, nullable=False, comment="盘点日期")
    company_entity = Column(String(100), nullable=True, comment="主体公司筛选")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/IN_PROGRESS/SUBMITTED/CLOSED",
    )
    surplus_count = Column(Integer, nullable=False, default=0, comment="盘盈数")
    deficit_count = Column(Integer, nullable=False, default=0, comment="盘亏数")
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")


class FixedAssetInventoryLine(Base, TimestampMixin):
    """固定资产盘点明细。"""

    __tablename__ = "fal_fixed_asset_inventory_lines"
    __table_args__ = (
        Index("ix_fal_inv_line_task", "tenant_id", "inventory_id"),
        Index("ix_fal_inv_line_diff", "tenant_id", "diff_type"),
        {"comment": "固定资产盘点明细"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    inventory_id = Column(
        Integer,
        ForeignKey("fal_fixed_asset_inventories.id"),
        nullable=False,
        comment="盘点单ID",
    )
    asset_id = Column(
        Integer, ForeignKey("fal_fixed_assets.id"), nullable=True, comment="账面资产ID"
    )
    asset_code = Column(String(40), nullable=True, comment="资产编码")
    book_status = Column(String(24), nullable=True, comment="账面状态")
    physical_found = Column(Boolean, nullable=False, default=True, comment="实盘是否找到")
    physical_location = Column(String(200), nullable=True, comment="实盘地点")
    qr_scanned = Column(String(80), nullable=True, comment="扫描到的二维码")
    diff_type = Column(
        String(24),
        nullable=False,
        default="MATCH",
        comment="差异: MATCH/SURPLUS/DEFICIT/LOCATION_MISMATCH",
    )
    note = Column(String(500), nullable=True, comment="差异说明")


class FixedAssetDisposal(Base, TimestampMixin):
    """资产处置审批（报废/出售）。"""

    __tablename__ = "fal_fixed_asset_disposals"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "disposal_no", name="uq_fal_disposal_no"
        ),
        Index("ix_fal_disposal_status", "tenant_id", "status"),
        {"comment": "固定资产处置单"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    disposal_no = Column(String(40), nullable=False, comment="处置单号")
    asset_id = Column(
        Integer, ForeignKey("fal_fixed_assets.id"), nullable=False, comment="资产ID"
    )
    asset_code = Column(String(40), nullable=False, comment="资产编码快照")
    disposal_type = Column(
        String(24), nullable=False, comment="处置类型: SCRAP/SALE"
    )
    disposal_date = Column(Date, nullable=False, comment="处置日期")
    original_cost = Column(Numeric(14, 2), nullable=False, comment="原值")
    accumulated_depreciation = Column(
        Numeric(14, 2), nullable=False, comment="累计折旧"
    )
    impairment_provision = Column(
        Numeric(14, 2), nullable=False, default=0, comment="减值准备"
    )
    net_book_value = Column(Numeric(14, 2), nullable=False, comment="净值")
    disposal_proceeds = Column(
        Numeric(14, 2), nullable=False, default=0, comment="处置收入"
    )
    gain_or_loss = Column(Numeric(14, 2), nullable=False, default=0, comment="处置损益")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/PENDING/APPROVED/REJECTED/POSTED",
    )
    journal_draft = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=True,
        comment="会计凭证草稿 JSON",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")


class PrototypeAssetConversion(Base, TimestampMixin):
    """样机/存货用途转换审批与台账（ZG-019/081/082/148）。"""

    __tablename__ = "fal_prototype_asset_conversions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "conversion_no", name="uq_fal_conversion_no"
        ),
        Index("ix_fal_conversion_status", "tenant_id", "status"),
        Index("ix_fal_conversion_path", "tenant_id", "conversion_path"),
        {"comment": "样机用途转换台账"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    conversion_no = Column(String(40), nullable=False, comment="转换单号")
    conversion_path = Column(
        String(48),
        nullable=False,
        comment=(
            "转换路径: PROTOTYPE_TO_FIXED_ASSET / PROTOTYPE_TO_LONG_TERM_PREPAID / "
            "PROTOTYPE_TO_INVENTORY_SALES / INVENTORY_TO_FIXED_ASSET"
        ),
    )
    source_ref = Column(String(80), nullable=False, comment="源样机/存货编号")
    source_name = Column(String(200), nullable=False, comment="源名称")
    company_entity = Column(String(100), nullable=False, comment="主体公司")
    before_original_cost = Column(
        Numeric(14, 2), nullable=False, comment="转换前账面原值"
    )
    before_accumulated = Column(
        Numeric(14, 2), nullable=False, default=0, comment="转换前累计摊销/折旧"
    )
    before_net_value = Column(Numeric(14, 2), nullable=False, comment="转换前净值")
    after_account = Column(
        String(80), nullable=False, comment="转换后科目"
    )
    after_book_value = Column(
        Numeric(14, 2), nullable=False, comment="转换后入账价值"
    )
    amortization_months = Column(
        Integer, nullable=True, comment="长期待摊摊销月数（ZG-019）"
    )
    sales_revenue = Column(
        Numeric(14, 2), nullable=True, comment="转销售确认收入（ZG-148）"
    )
    cogs_amount = Column(
        Numeric(14, 2), nullable=True, comment="结转营业成本"
    )
    target_asset_id = Column(
        Integer, ForeignKey("fal_fixed_assets.id"), nullable=True, comment="转固后资产ID"
    )
    pending_asset_category = Column(
        String(80), nullable=True, comment="转固待创建资产类别"
    )
    pending_acceptance_attachment_url = Column(
        String(500), nullable=True, comment="转固验收附件"
    )
    pending_custodian = Column(String(100), nullable=True, comment="转固保管人")
    pending_location = Column(String(200), nullable=True, comment="转固存放地点")
    status = Column(
        String(24),
        nullable=False,
        default="DRAFT",
        comment="状态: DRAFT/PENDING/APPROVED/REJECTED/POSTED",
    )
    journal_draft = Column(
        Text().with_variant(LONGTEXT(), "mysql"),
        nullable=False,
        comment="账务处理分录建议 JSON",
    )
    notes = Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approved_at = Column(DateTime, nullable=True, comment="审批时间")
