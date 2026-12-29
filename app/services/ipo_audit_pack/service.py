# -*- coding: utf-8 -*-
"""IPO 审计证据包只读聚合服务。"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter
from app.services.ipo_audit_pack.masking import apply_mask_inplace, mask_records
from app.services.ipo_audit_pack.scanners import EvidenceScanners
from app.services.ipo_audit_pack.scoring import compute_readiness


def parse_period(
    period: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> tuple:
    """解析会计期间，返回 (start, end) 或 (None, None)。

    支持 ``YYYY-MM`` 或显式 year/month。
    """
    if period:
        parts = period.strip().split("-")
        if len(parts) != 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="会计期间格式应为 YYYY-MM",
            )
        try:
            y, m = int(parts[0]), int(parts[1])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="会计期间格式应为 YYYY-MM",
            ) from exc
        if m < 1 or m > 12:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="月份必须在 1-12 之间",
            )
        return get_month_range_by_ym(y, m)

    if year is not None and month is not None:
        if month < 1 or month > 12:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="月份必须在 1-12 之间",
            )
        return get_month_range_by_ym(year, month)

    return None, None


class IpoAuditPackService:
    """纯只读：完整性体检、时间轴、概览聚合。"""

    def __init__(self, db: Session, *, can_view_sensitive: bool = False):
        self.db = db
        self.can_view_sensitive = can_view_sensitive
        self.scanners = EvidenceScanners(db)

    def _get_project(self, project_id: int) -> Any:
        from app.models.project.core import Project

        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="项目不存在",
            )
        return project

    def _list_projects(
        self,
        *,
        project_ids: Optional[Sequence[int]] = None,
        keyword: Optional[str] = None,
        only_active: bool = True,
    ) -> List[Any]:
        from app.models.project.core import Project

        q = self.db.query(Project)
        if only_active:
            q = q.filter(Project.is_active.is_(True))
        if project_ids:
            q = q.filter(Project.id.in_(list(project_ids)))
        q = apply_keyword_filter(
            q, Project, keyword, ["project_code", "project_name", "customer_name"]
        )
        return q.order_by(Project.id.desc()).all()

    def healthcheck_project(
        self,
        project_id: int,
        *,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        include_evidence: bool = True,
    ) -> Dict[str, Any]:
        """单项目 IPO 证据链完整性体检。"""
        project = self._get_project(project_id)
        nodes = self.scanners.scan_all(
            project, period_start=period_start, period_end=period_end
        )
        readiness = compute_readiness(nodes)

        # 合并扫描明细（含 evidence_items）到评分节点
        by_key = {n["key"]: n for n in nodes}
        merged_nodes = []
        for scored in readiness["nodes"]:
            raw = by_key.get(scored["key"], {})
            node = {**scored, "evidence_items": raw.get("evidence_items") or []}
            if not include_evidence:
                node.pop("evidence_items", None)
            else:
                apply_mask_inplace(node, can_view_sensitive=self.can_view_sensitive)
            merged_nodes.append(node)

        return {
            "project_id": project.id,
            "project_code": getattr(project, "project_code", None),
            "project_name": getattr(project, "project_name", None),
            "customer_name": getattr(project, "customer_name", None),
            "stage": getattr(project, "stage", None),
            "status": getattr(project, "status", None),
            "period_start": period_start.isoformat() if period_start else None,
            "period_end": period_end.isoformat() if period_end else None,
            "readiness_score": readiness["readiness_score"],
            "risk_level": readiness["risk_level"],
            "node_counts": readiness["node_counts"],
            "gap_count": readiness["gap_count"],
            "nodes": merged_nodes,
            "checked_at": datetime.utcnow().isoformat() + "Z",
        }

    def healthcheck_batch(
        self,
        *,
        project_ids: Optional[Sequence[int]] = None,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        include_evidence: bool = False,
    ) -> Dict[str, Any]:
        """多项目体检汇总。"""
        projects = self._list_projects(project_ids=project_ids)
        results = [
            self.healthcheck_project(
                int(p.id),
                period_start=period_start,
                period_end=period_end,
                include_evidence=include_evidence,
            )
            for p in projects
        ]
        if not results:
            return {
                "period_start": period_start.isoformat() if period_start else None,
                "period_end": period_end.isoformat() if period_end else None,
                "summary": {
                    "project_count": 0,
                    "avg_readiness_score": 0,
                    "risk_counts": {
                        "low": 0,
                        "medium": 0,
                        "high": 0,
                        "critical": 0,
                    },
                },
                "projects": [],
            }

        risk_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        total_score = 0.0
        for r in results:
            risk_counts[r["risk_level"]] = risk_counts.get(r["risk_level"], 0) + 1
            total_score += float(r["readiness_score"])

        return {
            "period_start": period_start.isoformat() if period_start else None,
            "period_end": period_end.isoformat() if period_end else None,
            "summary": {
                "project_count": len(results),
                "avg_readiness_score": round(total_score / len(results), 2),
                "risk_counts": risk_counts,
            },
            "projects": results,
        }

    def overview(
        self,
        *,
        keyword: Optional[str] = None,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        pagination: Optional[PaginationParams] = None,
        risk_level: Optional[str] = None,
    ) -> Dict[str, Any]:
        """工作台总览：红黄绿就绪度列表。"""
        projects = self._list_projects(keyword=keyword)
        rows = []
        for p in projects:
            check = self.healthcheck_project(
                int(p.id),
                period_start=period_start,
                period_end=period_end,
                include_evidence=False,
            )
            if risk_level and check["risk_level"] != risk_level:
                continue
            rows.append(
                {
                    "project_id": check["project_id"],
                    "project_code": check["project_code"],
                    "project_name": check["project_name"],
                    "customer_name": check["customer_name"],
                    "stage": check["stage"],
                    "readiness_score": check["readiness_score"],
                    "risk_level": check["risk_level"],
                    "gap_count": check["gap_count"],
                    "node_counts": check["node_counts"],
                }
            )

        total = len(rows)
        if pagination is not None:
            page_rows = rows[
                pagination.offset : pagination.offset + pagination.limit
            ]
            page = pagination.page
            page_size = pagination.page_size
        else:
            page_rows = rows
            page = 1
            page_size = total or 20

        risk_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for r in rows:
            risk_counts[r["risk_level"]] = risk_counts.get(r["risk_level"], 0) + 1

        avg = (
            round(sum(r["readiness_score"] for r in rows) / total, 2) if total else 0
        )
        return {
            "summary": {
                "project_count": total,
                "avg_readiness_score": avg,
                "risk_counts": risk_counts,
            },
            "items": page_rows,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def timeline(
        self,
        project_id: int,
        *,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> Dict[str, Any]:
        """全链路追溯时间轴。"""
        check = self.healthcheck_project(
            project_id,
            period_start=period_start,
            period_end=period_end,
            include_evidence=True,
        )
        events: List[Dict[str, Any]] = []
        for node in check["nodes"]:
            for item in node.get("evidence_items") or []:
                events.append(
                    {
                        "node_key": node["key"],
                        "node_name": node["name"],
                        "node_status": node["status"],
                        "ref_no": item.get("ref_no"),
                        "kind": item.get("kind") or node["key"],
                        "status": item.get("status"),
                        "event_at": item.get("event_at"),
                        "summary": item.get("summary"),
                        "detail": mask_records(
                            [item], can_view_sensitive=self.can_view_sensitive
                        )[0],
                    }
                )

        def _sort_key(ev: Dict[str, Any]) -> str:
            return ev.get("event_at") or ""

        events.sort(key=_sort_key)
        return {
            "project_id": check["project_id"],
            "project_code": check["project_code"],
            "project_name": check["project_name"],
            "readiness_score": check["readiness_score"],
            "risk_level": check["risk_level"],
            "events": events,
            "event_count": len(events),
        }

    def resolve_export_targets(
        self,
        *,
        project_id: Optional[int] = None,
        project_ids: Optional[Sequence[int]] = None,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """解析导出目标并返回含完整证据的体检结果列表。"""
        ids: Optional[List[int]] = None
        if project_id is not None:
            ids = [int(project_id)]
        elif project_ids:
            ids = [int(i) for i in project_ids]

        if ids:
            return [
                self.healthcheck_project(
                    i,
                    period_start=period_start,
                    period_end=period_end,
                    include_evidence=True,
                )
                for i in ids
            ]

        batch = self.healthcheck_batch(
            period_start=period_start,
            period_end=period_end,
            include_evidence=True,
        )
        return list(batch["projects"])
