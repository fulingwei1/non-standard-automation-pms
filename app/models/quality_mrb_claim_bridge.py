# -*- coding: utf-8 -*-
"""质检隔离 / MRB / 供应商索赔联动模型（独立模块，不改动并行分支）。"""

from sqlalchemy import (
    Boolean,
    Column,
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


class QualityNcr(Base, TimestampMixin):
    """不合格品报告（NCR）。"""

    __tablename__ = "quality_ncrs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "ncr_no", name="uq_quality_ncr_no"),
        UniqueConstraint(
            "tenant_id", "source_inspection_id", name="uq_quality_ncr_inspection"
        ),
        Index("idx_quality_ncr_status", "tenant_id", "status"),
        {"comment": "不合格品报告"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    ncr_no = Column(String(40), nullable=False, comment="NCR单号")
    source_type = Column(String(20), nullable=False, comment="来源: IQC/IPQC")
    source_inspection_id = Column(Integer, nullable=False, comment="质检记录ID")
    material_id = Column(Integer, nullable=True, comment="物料ID")
    batch_no = Column(String(80), nullable=True, comment="批次号")
    project_id = Column(Integer, nullable=True, comment="项目ID")
    purchase_order_id = Column(Integer, nullable=True, comment="原采购单ID")
    vendor_id = Column(Integer, nullable=True, comment="供应商ID")
    defect_qty = Column(Numeric(14, 4), nullable=False, default=0, comment="不合格数量")
    defect_type = Column(String(80), nullable=True, comment="不良类型")
    defect_description = Column(Text, nullable=True, comment="不良描述")
    evidence_links = Column(Text, nullable=True, comment="证据链接JSON")
    status = Column(
        String(24),
        nullable=False,
        default="OPEN",
        comment="状态: OPEN/MRB_PENDING/DECIDED/CLOSED",
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    request_id = Column(String(64), nullable=True, comment="幂等请求号")


class QualityIsolationLot(Base, TimestampMixin):
    """不合格品隔离区批次。"""

    __tablename__ = "quality_isolation_lots"
    __table_args__ = (
        UniqueConstraint("tenant_id", "lot_no", name="uq_quality_isolation_lot_no"),
        UniqueConstraint("tenant_id", "ncr_id", name="uq_quality_isolation_ncr"),
        Index("idx_quality_isolation_status", "tenant_id", "status"),
        Index("idx_quality_isolation_batch", "tenant_id", "batch_no", "material_id"),
        {"comment": "不合格品隔离区"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    lot_no = Column(String(40), nullable=False, comment="隔离批次号")
    ncr_id = Column(
        Integer, ForeignKey("quality_ncrs.id"), nullable=False, comment="NCR ID"
    )
    material_id = Column(Integer, nullable=True, comment="物料ID")
    batch_no = Column(String(80), nullable=True, comment="物料批次号")
    qty = Column(Numeric(14, 4), nullable=False, default=0, comment="隔离数量")
    status = Column(
        String(24),
        nullable=False,
        default="ISOLATED",
        comment="状态: ISOLATED/RELEASED/CONSUMED",
    )
    location_code = Column(String(80), nullable=True, default="Q-HOLD", comment="隔离库位")
    locked = Column(Boolean, nullable=False, default=True, comment="是否禁止领用/出库")
    released_at = Column(DateTime, nullable=True, comment="解除隔离时间")
    released_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="放行人")


class QualityMrbDecision(Base, TimestampMixin):
    """MRB 物料评审委员会处置决议。"""

    __tablename__ = "quality_mrb_decisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "decision_no", name="uq_quality_mrb_decision_no"),
        UniqueConstraint("tenant_id", "ncr_id", name="uq_quality_mrb_ncr"),
        Index("idx_quality_mrb_disposition", "tenant_id", "disposition"),
        {"comment": "MRB处置决议"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    decision_no = Column(String(40), nullable=False, comment="决议单号")
    ncr_id = Column(
        Integer, ForeignKey("quality_ncrs.id"), nullable=False, comment="NCR ID"
    )
    isolation_lot_id = Column(
        Integer, ForeignKey("quality_isolation_lots.id"), nullable=True, comment="隔离批次ID"
    )
    disposition = Column(
        String(24),
        nullable=False,
        comment="处置: RETURN_REPLACE/REWORK/CONCESSION/SCRAP",
    )
    quality_vote = Column(String(20), nullable=True, comment="品质意见")
    engineering_vote = Column(String(20), nullable=True, comment="工程意见")
    purchasing_vote = Column(String(20), nullable=True, comment="采购意见")
    production_vote = Column(String(20), nullable=True, comment="生产意见")
    risk_assessment = Column(Text, nullable=True, comment="工程风险评估(特采必填)")
    approver_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="审批人")
    approver_sign = Column(String(120), nullable=True, comment="审批人签字留痕")
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=False, comment="决议人")
    decided_at = Column(DateTime, nullable=False, comment="决议时间")
    remark = Column(Text, nullable=True, comment="备注")
    request_id = Column(String(64), nullable=True, comment="幂等请求号")


class QualityDownstreamDoc(Base, TimestampMixin):
    """MRB 下游联动单据（退供/补采/返工/报废）。"""

    __tablename__ = "quality_downstream_docs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "doc_no", name="uq_quality_downstream_doc_no"),
        UniqueConstraint(
            "tenant_id",
            "mrb_decision_id",
            "doc_type",
            name="uq_quality_downstream_type",
        ),
        Index("idx_quality_downstream_ncr", "tenant_id", "ncr_id"),
        {"comment": "MRB下游联动单据"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    doc_no = Column(String(40), nullable=False, comment="单据号")
    doc_type = Column(
        String(32),
        nullable=False,
        comment="类型: RETURN_VENDOR/URGENT_PURCHASE/REWORK_TASK/SCRAP",
    )
    ncr_id = Column(
        Integer, ForeignKey("quality_ncrs.id"), nullable=False, comment="NCR ID"
    )
    mrb_decision_id = Column(
        Integer,
        ForeignKey("quality_mrb_decisions.id"),
        nullable=False,
        comment="MRB决议ID",
    )
    project_id = Column(Integer, nullable=True, comment="关联项目")
    purchase_order_id = Column(Integer, nullable=True, comment="关联采购单")
    purchase_request_id = Column(Integer, nullable=True, comment="紧急补采申请ID")
    rework_order_id = Column(Integer, nullable=True, comment="返工单ID")
    qty = Column(Numeric(14, 4), nullable=False, default=0, comment="数量")
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    status = Column(String(24), nullable=False, default="OPEN", comment="状态")
    payload_json = Column(Text, nullable=True, comment="扩展JSON")


class SupplierQualityClaim(Base, TimestampMixin):
    """供应商质量索赔/扣款单。"""

    __tablename__ = "supplier_quality_claims"
    __table_args__ = (
        UniqueConstraint("tenant_id", "claim_no", name="uq_supplier_quality_claim_no"),
        UniqueConstraint(
            "tenant_id", "ncr_id", "claim_type", name="uq_supplier_quality_claim_ncr"
        ),
        Index("idx_supplier_quality_claim_vendor", "tenant_id", "vendor_id"),
        Index("idx_supplier_quality_claim_status", "tenant_id", "status"),
        {"comment": "供应商质量索赔扣款"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    claim_no = Column(String(40), nullable=False, comment="索赔单号")
    ncr_id = Column(
        Integer, ForeignKey("quality_ncrs.id"), nullable=False, comment="NCR ID"
    )
    mrb_decision_id = Column(
        Integer, ForeignKey("quality_mrb_decisions.id"), nullable=True, comment="MRB决议ID"
    )
    vendor_id = Column(Integer, nullable=False, comment="供应商ID")
    project_id = Column(Integer, nullable=True, comment="项目ID")
    claim_type = Column(
        String(32),
        nullable=False,
        comment="类型: RETURN/REWORK_FEE/EXPRESS_FREIGHT/SCRAP_LOSS",
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="索赔金额")
    evidence_links = Column(Text, nullable=True, comment="证据链接JSON")
    vendor_confirm_status = Column(
        String(24),
        nullable=False,
        default="PENDING",
        comment="供应商确认: PENDING/CONFIRMED/DISPUTED",
    )
    settlement_deducted = Column(
        Boolean, nullable=False, default=False, comment="对账扣减标记"
    )
    status = Column(
        String(24), nullable=False, default="OPEN", comment="状态: OPEN/CLOSED/CANCELLED"
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
    request_id = Column(String(64), nullable=True, comment="幂等请求号")
    remark = Column(Text, nullable=True, comment="备注")


class QualityCostEntry(Base, TimestampMixin):
    """质量失败成本（COQ）归集。"""

    __tablename__ = "quality_cost_entries"
    __table_args__ = (
        UniqueConstraint("tenant_id", "entry_no", name="uq_quality_cost_entry_no"),
        UniqueConstraint(
            "tenant_id",
            "ncr_id",
            "cost_category",
            "source_doc_type",
            "source_doc_id",
            name="uq_quality_cost_source",
        ),
        Index("idx_quality_cost_project", "tenant_id", "project_id"),
        {"comment": "质量失败成本归集"},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID")
    entry_no = Column(String(40), nullable=False, comment="归集单号")
    ncr_id = Column(
        Integer, ForeignKey("quality_ncrs.id"), nullable=False, comment="NCR ID"
    )
    project_id = Column(Integer, nullable=True, comment="项目ID")
    cost_category = Column(
        String(32),
        nullable=False,
        comment="类别: REWORK_LABOR/REWORK_MATERIAL/SCRAP/RETURN/FREIGHT/OTHER",
    )
    amount = Column(Numeric(14, 2), nullable=False, default=0, comment="金额")
    labor_hours = Column(Numeric(12, 2), nullable=False, default=0, comment="返工工时")
    source_doc_type = Column(String(32), nullable=True, comment="来源单据类型")
    source_doc_id = Column(Integer, nullable=True, comment="来源单据ID")
    remark = Column(Text, nullable=True, comment="备注")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, comment="创建人")
