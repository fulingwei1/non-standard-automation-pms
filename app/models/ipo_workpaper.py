# -*- coding: utf-8 -*-
"""发行人 IPO 四大循环迎检底稿包与合规整改台账。"""

from sqlalchemy import (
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


class IpoWorkpaperPackage(Base, TimestampMixin):
    """四大循环迎检底稿包生成记录。"""

    __tablename__ = "ipo_workpaper_packages"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    package_no = Column(String(40), nullable=False, comment="底稿包编号")
    report_period = Column(
        String(20), nullable=False, comment="报告期，如 2026-Q4 / 2026-FY"
    )
    period_start = Column(Date, nullable=False, comment="报告期起始")
    period_end = Column(Date, nullable=False, comment="报告期截止")
    status = Column(
        String(20),
        nullable=False,
        default="READY",
        comment="状态：GENERATING/READY/FAILED",
    )
    cycle_summary_json = Column(
        Text, nullable=False, default="{}", comment="四大循环健康度与表清单摘要 JSON"
    )
    redlight_count = Column(
        Integer, nullable=False, default=0, comment="本次检出红灯数"
    )
    file_name = Column(String(200), nullable=True, comment="导出 ZIP 文件名")
    file_size = Column(Integer, nullable=True, comment="导出 ZIP 字节数")
    checksum_sha256 = Column(String(64), nullable=True, comment="ZIP SHA256")
    generated_by = Column(
        Integer, ForeignKey("users.id"), nullable=False, comment="生成人"
    )
    generated_at = Column(DateTime, nullable=True, comment="生成完成时间")
    error_message = Column(Text, nullable=True, comment="失败原因")
    remark = Column(Text, nullable=True, comment="备注")

    generator = relationship("User", foreign_keys=[generated_by])
    findings = relationship(
        "IpoComplianceFinding",
        back_populates="package",
        lazy="dynamic",
    )

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "package_no", name="uq_ipo_workpaper_pkg_tenant_no"
        ),
        Index("idx_ipo_workpaper_pkg_tenant_period", "tenant_id", "report_period"),
        Index("idx_ipo_workpaper_pkg_tenant_status", "tenant_id", "status"),
        {"comment": "IPO四大循环迎检底稿包"},
    )


class IpoComplianceFinding(Base, TimestampMixin):
    """发行人整改追踪台账（红灯沉淀）。"""

    __tablename__ = "ipo_compliance_findings"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    tenant_id = Column(
        Integer, ForeignKey("tenants.id"), nullable=False, comment="租户ID"
    )
    package_id = Column(
        Integer,
        ForeignKey("ipo_workpaper_packages.id"),
        nullable=True,
        comment="关联底稿包ID",
    )
    finding_no = Column(String(40), nullable=False, comment="整改单号")
    cycle_key = Column(
        String(20),
        nullable=False,
        comment="所属循环：REVENUE/COST/INVENTORY/VOUCHER",
    )
    anomaly_type = Column(
        String(40),
        nullable=False,
        comment="异常类型码",
    )
    severity = Column(
        String(20),
        nullable=False,
        default="RED",
        comment="严重度：YELLOW/RED/CRITICAL",
    )
    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, comment="相关项目"
    )
    related_project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, comment="串项对端项目"
    )
    title = Column(String(200), nullable=False, comment="红灯标题")
    detail_json = Column(
        Text, nullable=False, default="{}", comment="明细证据 JSON"
    )
    status = Column(
        String(20),
        nullable=False,
        default="OPEN",
        comment="OPEN/ASSIGNED/IN_PROGRESS/RESOLVED/CLOSED",
    )
    owner_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, comment="整改责任人"
    )
    due_date = Column(Date, nullable=True, comment="整改截止日")
    evidence_note = Column(Text, nullable=True, comment="整改证据说明")
    evidence_file_path = Column(String(500), nullable=True, comment="整改证据附件路径")
    reviewed_by = Column(
        Integer, ForeignKey("users.id"), nullable=True, comment="复核人"
    )
    reviewed_at = Column(DateTime, nullable=True, comment="复核时间")
    review_note = Column(Text, nullable=True, comment="复核意见")
    amount_impact = Column(
        Numeric(14, 2), nullable=True, comment="金额影响（元）"
    )

    package = relationship("IpoWorkpaperPackage", back_populates="findings")
    project = relationship("Project", foreign_keys=[project_id])
    related_project = relationship("Project", foreign_keys=[related_project_id])
    owner = relationship("User", foreign_keys=[owner_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "finding_no", name="uq_ipo_compliance_finding_tenant_no"
        ),
        Index("idx_ipo_finding_tenant_status", "tenant_id", "status"),
        Index("idx_ipo_finding_tenant_cycle", "tenant_id", "cycle_key"),
        Index("idx_ipo_finding_tenant_type", "tenant_id", "anomaly_type"),
        Index("idx_ipo_finding_tenant_project", "tenant_id", "project_id"),
        {"comment": "IPO发行人合规整改台账"},
    )
