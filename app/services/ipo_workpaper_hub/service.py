# -*- coding: utf-8 -*-
"""发行人 IPO 合规总控台服务：扫描、打包、整改闭环。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_pagination
from app.models.ipo_workpaper import IpoComplianceFinding, IpoWorkpaperPackage
from app.services.ipo_workpaper_hub.adapters import SourceAdapters, table_ready
from app.services.ipo_workpaper_hub.anomaly_scanner import CrossProjectCostAnomalyScanner
from app.services.ipo_workpaper_hub.constants import (
    FINDING_STATUS_ASSIGNED,
    FINDING_STATUS_CLOSED,
    FINDING_STATUS_IN_PROGRESS,
    FINDING_STATUS_OPEN,
    FINDING_STATUS_RESOLVED,
    PACKAGE_STATUS_FAILED,
    PACKAGE_STATUS_READY,
)
from app.services.ipo_workpaper_hub.cycles import build_all_cycles, cycle_catalog
from app.services.ipo_workpaper_hub.exporter import IpoFourCycleExporter
from app.services.ipo_workpaper_hub.period import parse_report_period
from app.utils.number_generator import generate_sequential_no


def require_tenant_id(user: Any) -> int:
    tenant_id = getattr(user, "tenant_id", None)
    if tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少 tenant_id，无法执行多租户隔离操作",
        )
    return int(tenant_id)


class IpoWorkpaperHubService:
    """四大循环迎检底稿 + 跨项目成本异常 + 整改台账。"""

    def __init__(self, db: Session, user: Any):
        self.db = db
        self.user = user
        self.tenant_id = require_tenant_id(user)
        self.exporter = IpoFourCycleExporter()

    def tables_ready(self) -> bool:
        return table_ready(self.db, IpoWorkpaperPackage) and table_ready(
            self.db, IpoComplianceFinding
        )

    def _adapters(self) -> SourceAdapters:
        return SourceAdapters(self.db, self.tenant_id)

    def dashboard(self, report_period: Optional[str] = None) -> Dict[str, Any]:
        """四大循环合规健康度总览。"""
        if report_period:
            period_label, start, end = parse_report_period(report_period)
        else:
            today = date.today()
            q = (today.month - 1) // 3 + 1
            period_label, start, end = parse_report_period(f"{today.year}-Q{q}")

        adapters = self._adapters()
        scanner = CrossProjectCostAnomalyScanner(adapters)
        anomaly = scanner.scan(period_start=start, period_end=end)
        cycles = build_all_cycles(
            adapters, period_start=start, period_end=end, anomaly_result=anomaly
        )
        open_findings = 0
        if self.tables_ready():
            open_findings = (
                self.db.query(IpoComplianceFinding)
                .filter(
                    IpoComplianceFinding.tenant_id == self.tenant_id,
                    IpoComplianceFinding.status.in_(
                        (
                            FINDING_STATUS_OPEN,
                            FINDING_STATUS_ASSIGNED,
                            FINDING_STATUS_IN_PROGRESS,
                        )
                    ),
                )
                .count()
            )

        return {
            "report_period": period_label,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "total_redlights": anomaly["redlight_count"],
            "open_findings": open_findings,
            "by_anomaly_type": anomaly.get("by_type") or {},
            "cycles": [
                {
                    "key": c["key"],
                    "name": c["name"],
                    "health_score": c["health_score"],
                    "issue_count": c["issue_count"],
                    "table_count": len(c.get("tables") or []),
                }
                for c in cycles
            ],
            "rdm_summary": next((c["rdm_summary"] for c in cycles if "rdm_summary" in c), None),
            "catalog": cycle_catalog(),
            "gaps": anomaly.get("gaps") or [],
        }

    def scan_anomalies(self, report_period: str) -> Dict[str, Any]:
        period_label, start, end = parse_report_period(report_period)
        adapters = self._adapters()
        result = CrossProjectCostAnomalyScanner(adapters).scan(
            period_start=start, period_end=end
        )
        result["report_period"] = period_label
        result.pop("margin_rows", None)
        return result

    def generate_package(
        self,
        report_period: str,
        *,
        persist_findings: bool = True,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        """一键生成底稿包：扫描 → 组装 → ZIP 元数据 → 红灯沉淀整改台账。"""
        if not self.tables_ready():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="IPO 底稿表未安装，请执行 20261230_ipo_four_cycle_workpaper 增量迁移",
            )

        period_label, start, end = parse_report_period(report_period)
        try:
            adapters = self._adapters()
            anomaly = CrossProjectCostAnomalyScanner(adapters).scan(
                period_start=start, period_end=end
            )
            cycles = build_all_cycles(
                adapters, period_start=start, period_end=end, anomaly_result=anomaly
            )
            package_no = generate_sequential_no(
                self.db,
                IpoWorkpaperPackage,
                "package_no",
                "IWP",
                date_format="%y%m%d",
                seq_length=3,
                separator="-",
                tenant_id=self.tenant_id,
            )
            raw = self.exporter.build_zip_bytes(
                report_period=period_label,
                period_start=start.isoformat(),
                period_end=end.isoformat(),
                cycles=cycles,
                findings=anomaly.get("findings") or [],
                package_no=package_no,
                gaps=anomaly.get("gaps") or [],
            )
            file_name = f"ipo_four_cycle_{period_label}_{package_no}.zip".replace(
                "/", "-"
            )
            summary = {
                "cycles": [
                    {
                        "key": c["key"],
                        "name": c["name"],
                        "health_score": c["health_score"],
                        "issue_count": c["issue_count"],
                        "tables": [t["name"] for t in c.get("tables") or []],
                    }
                    for c in cycles
                ],
                "gaps": anomaly.get("gaps") or [],
                "by_anomaly_type": anomaly.get("by_type") or {},
            }
            pkg = IpoWorkpaperPackage(
                tenant_id=self.tenant_id,
                package_no=package_no,
                report_period=period_label,
                period_start=start,
                period_end=end,
                status=PACKAGE_STATUS_READY,
                cycle_summary_json=json.dumps(summary, ensure_ascii=False),
                redlight_count=int(anomaly.get("redlight_count") or 0),
                file_name=file_name,
                file_size=len(raw),
                checksum_sha256=self.exporter.sha256(raw),
                generated_by=self.user.id,
                generated_at=datetime.now(),
                remark=remark,
            )
            self.db.add(pkg)
            self.db.flush()

            finding_ids: List[int] = []
            if persist_findings:
                finding_ids = self._persist_findings(
                    package_id=pkg.id,
                    findings=anomaly.get("findings") or [],
                    period_end=end,
                )

            self.db.commit()
            self.db.refresh(pkg)
            return {
                "package": self._serialize_package(pkg),
                "zip_bytes": raw,
                "finding_ids": finding_ids,
                "redlight_count": pkg.redlight_count,
            }
        except HTTPException:
            self.db.rollback()
            raise
        except Exception as exc:
            self.db.rollback()
            try:
                failed_no = generate_sequential_no(
                    self.db,
                    IpoWorkpaperPackage,
                    "package_no",
                    "IWP",
                    date_format="%y%m%d",
                    seq_length=3,
                    separator="-",
                    tenant_id=self.tenant_id,
                )
                failed = IpoWorkpaperPackage(
                    tenant_id=self.tenant_id,
                    package_no=failed_no,
                    report_period=period_label,
                    period_start=start,
                    period_end=end,
                    status=PACKAGE_STATUS_FAILED,
                    cycle_summary_json="{}",
                    redlight_count=0,
                    generated_by=self.user.id,
                    generated_at=datetime.now(),
                    error_message=str(exc)[:1000],
                    remark=remark,
                )
                self.db.add(failed)
                self.db.commit()
            except Exception:
                self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"底稿包生成失败: {exc}",
            ) from exc

    def export_zip(self, report_period: str, *, remark: Optional[str] = None):
        """生成并返回 StreamingResponse。"""
        result = self.generate_package(
            report_period, persist_findings=True, remark=remark
        )
        pkg = result["package"]
        return self.exporter.as_streaming_response(
            result["zip_bytes"], pkg.get("file_name") or "ipo_four_cycle.zip"
        ), result

    def list_packages(
        self,
        *,
        report_period: Optional[str] = None,
        pagination: Optional[PaginationParams] = None,
    ) -> Dict[str, Any]:
        if not self.tables_ready():
            return {"items": [], "total": 0, "page": 1, "page_size": 20}
        q = self.db.query(IpoWorkpaperPackage).filter(
            IpoWorkpaperPackage.tenant_id == self.tenant_id
        )
        if report_period:
            label, _, _ = parse_report_period(report_period)
            q = q.filter(IpoWorkpaperPackage.report_period == label)
        total = q.count()
        q = q.order_by(IpoWorkpaperPackage.id.desc())
        if pagination:
            q = apply_pagination(q, pagination.offset, pagination.limit)
            page = pagination.page
            page_size = pagination.page_size
        else:
            page, page_size = 1, total or 20
        items = [self._serialize_package(p) for p in q.all()]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def list_findings(
        self,
        *,
        status_filter: Optional[str] = None,
        cycle_key: Optional[str] = None,
        anomaly_type: Optional[str] = None,
        pagination: Optional[PaginationParams] = None,
    ) -> Dict[str, Any]:
        if not self.tables_ready():
            return {"items": [], "total": 0, "page": 1, "page_size": 20}
        q = self.db.query(IpoComplianceFinding).filter(
            IpoComplianceFinding.tenant_id == self.tenant_id
        )
        if status_filter:
            q = q.filter(IpoComplianceFinding.status == status_filter)
        if cycle_key:
            q = q.filter(IpoComplianceFinding.cycle_key == cycle_key)
        if anomaly_type:
            q = q.filter(IpoComplianceFinding.anomaly_type == anomaly_type)
        total = q.count()
        q = q.order_by(IpoComplianceFinding.id.desc())
        if pagination:
            q = apply_pagination(q, pagination.offset, pagination.limit)
            page = pagination.page
            page_size = pagination.page_size
        else:
            page, page_size = 1, total or 20
        items = [self._serialize_finding(f) for f in q.all()]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def assign_finding(
        self,
        finding_id: int,
        *,
        owner_id: int,
        due_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        finding = self._get_finding(finding_id)
        finding.owner_id = owner_id
        finding.due_date = due_date or (date.today() + timedelta(days=14))
        finding.status = FINDING_STATUS_ASSIGNED
        self.db.commit()
        self.db.refresh(finding)
        return self._serialize_finding(finding)

    def resolve_finding(
        self,
        finding_id: int,
        *,
        evidence_note: str,
        evidence_file_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        finding = self._get_finding(finding_id)
        if not evidence_note or not evidence_note.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="整改证据说明不能为空",
            )
        finding.evidence_note = evidence_note.strip()
        finding.evidence_file_path = evidence_file_path
        finding.status = FINDING_STATUS_RESOLVED
        self.db.commit()
        self.db.refresh(finding)
        return self._serialize_finding(finding)

    def close_finding(
        self,
        finding_id: int,
        *,
        review_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        finding = self._get_finding(finding_id)
        if finding.status not in (FINDING_STATUS_RESOLVED, FINDING_STATUS_IN_PROGRESS):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="仅已提交整改证据的红灯可复核闭环",
            )
        finding.status = FINDING_STATUS_CLOSED
        finding.reviewed_by = self.user.id
        finding.reviewed_at = datetime.now()
        finding.review_note = review_note
        self.db.commit()
        self.db.refresh(finding)
        return self._serialize_finding(finding)

    def _get_finding(self, finding_id: int) -> IpoComplianceFinding:
        if not self.tables_ready():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="IPO 整改台账表未安装",
            )
        finding = (
            self.db.query(IpoComplianceFinding)
            .filter(
                IpoComplianceFinding.tenant_id == self.tenant_id,
                IpoComplianceFinding.id == finding_id,
            )
            .first()
        )
        if not finding:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="整改记录不存在或无权访问",
            )
        return finding

    def _persist_findings(
        self,
        *,
        package_id: int,
        findings: List[Dict[str, Any]],
        period_end: date,
    ) -> List[int]:
        ids: List[int] = []
        default_due = period_end + timedelta(days=14)
        for item in findings:
            finding_no = generate_sequential_no(
                self.db,
                IpoComplianceFinding,
                "finding_no",
                "ICF",
                date_format="%y%m%d",
                seq_length=3,
                separator="-",
                tenant_id=self.tenant_id,
            )
            row = IpoComplianceFinding(
                tenant_id=self.tenant_id,
                package_id=package_id,
                finding_no=finding_no,
                cycle_key=item.get("cycle_key") or "COST",
                anomaly_type=item.get("anomaly_type") or "UNKNOWN",
                severity=item.get("severity") or "RED",
                project_id=item.get("project_id"),
                related_project_id=item.get("related_project_id"),
                title=(item.get("title") or "合规红灯")[:200],
                detail_json=json.dumps(item.get("detail") or {}, ensure_ascii=False),
                status=FINDING_STATUS_OPEN,
                due_date=default_due,
                amount_impact=item.get("amount_impact"),
            )
            self.db.add(row)
            self.db.flush()
            ids.append(row.id)
        return ids

    @staticmethod
    def _serialize_package(pkg: IpoWorkpaperPackage) -> Dict[str, Any]:
        summary = {}
        try:
            summary = json.loads(pkg.cycle_summary_json or "{}")
        except Exception:
            summary = {}
        return {
            "id": pkg.id,
            "package_no": pkg.package_no,
            "report_period": pkg.report_period,
            "period_start": pkg.period_start.isoformat() if pkg.period_start else None,
            "period_end": pkg.period_end.isoformat() if pkg.period_end else None,
            "status": pkg.status,
            "redlight_count": pkg.redlight_count,
            "file_name": pkg.file_name,
            "file_size": pkg.file_size,
            "checksum_sha256": pkg.checksum_sha256,
            "generated_by": pkg.generated_by,
            "generated_at": (
                pkg.generated_at.isoformat() if pkg.generated_at else None
            ),
            "cycle_summary": summary,
            "error_message": pkg.error_message,
            "remark": pkg.remark,
        }

    @staticmethod
    def _serialize_finding(finding: IpoComplianceFinding) -> Dict[str, Any]:
        detail = {}
        try:
            detail = json.loads(finding.detail_json or "{}")
        except Exception:
            detail = {}
        return {
            "id": finding.id,
            "finding_no": finding.finding_no,
            "package_id": finding.package_id,
            "cycle_key": finding.cycle_key,
            "anomaly_type": finding.anomaly_type,
            "severity": finding.severity,
            "project_id": finding.project_id,
            "related_project_id": finding.related_project_id,
            "title": finding.title,
            "detail": detail,
            "status": finding.status,
            "owner_id": finding.owner_id,
            "due_date": finding.due_date.isoformat() if finding.due_date else None,
            "evidence_note": finding.evidence_note,
            "evidence_file_path": finding.evidence_file_path,
            "reviewed_by": finding.reviewed_by,
            "reviewed_at": (
                finding.reviewed_at.isoformat() if finding.reviewed_at else None
            ),
            "review_note": finding.review_note,
            "amount_impact": (
                float(finding.amount_impact)
                if finding.amount_impact is not None
                else None
            ),
        }
