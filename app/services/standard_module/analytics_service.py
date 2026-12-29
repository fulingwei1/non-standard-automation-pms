# -*- coding: utf-8 -*-
"""工程知识资产与复用效益看板：KPI、高低复用对比、模块红黑榜。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.standard_module import (
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
    ModuleIssueLink,
    ModuleUsage,
)
from app.services.standard_module.analytics_quality import (
    apply_created_range,
    module_quality_stats,
)
from app.services.standard_module.incentive_service import ModuleIncentiveService


class ModuleAnalyticsService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id
        self.incentive = ModuleIncentiveService(db, tenant_id)

    def overview(
        self,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        mods = self._filtered_modules(category=category, department_id=department_id)
        mod_ids = [m.id for m in mods]
        published = [m for m in mods if self._is_published(m)]
        active_versions = self._count_active_versions(mod_ids, date_from, date_to)
        pending_candidates = (
            self.db.query(func.count(AiModuleCandidate.id))
            .filter(
                AiModuleCandidate.tenant_id == self.tenant_id,
                AiModuleCandidate.status == "PENDING",
            )
            .scalar()
            or 0
        )

        reused_ids = self._modules_reused_in_projects(mod_ids, date_from, date_to)
        published_count = len(published)
        active_reuse_rate = (
            round(len(reused_ids & {m.id for m in published}) / published_count, 4)
            if published_count
            else 0.0
        )

        rules = self.incentive.get_or_create_rules()
        return {
            "filters": {
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
                "department_id": department_id,
                "category": category,
            },
            "asset_inventory": {
                "published_module_count": published_count,
                "active_version_count": active_versions,
                "pending_candidate_count": int(pending_candidates),
                "reused_module_count": len(reused_ids),
                "active_reuse_rate": active_reuse_rate,
            },
            "high_reuse_threshold": float(rules.high_reuse_threshold or 0.4),
        }

    def reuse_comparison(
        self,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        rules = self.incentive.get_or_create_rules()
        threshold = float(rules.high_reuse_threshold or 0.4)
        projects = self._projects_in_scope(department_id=department_id, date_from=date_from, date_to=date_to)
        high: List[Dict[str, Any]] = []
        low: List[Dict[str, Any]] = []

        for proj in projects:
            metrics = self._project_reuse_metrics(proj, category=category)
            if metrics["usage_count"] <= 0:
                continue
            bucket = high if metrics["reuse_rate"] >= threshold else low
            bucket.append(metrics)

        return {
            "threshold": threshold,
            "high_reuse": self._aggregate_project_bucket(high),
            "low_reuse": self._aggregate_project_bucket(low),
            "high_reuse_project_count": len(high),
            "low_reuse_project_count": len(low),
        }

    def rankings(
        self,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        category: Optional[str] = None,
        top_n: int = 10,
    ) -> Dict[str, Any]:
        mods = self._filtered_modules(category=category, department_id=department_id)
        red: List[Dict[str, Any]] = []
        black: List[Dict[str, Any]] = []

        for mod in mods:
            stats = module_quality_stats(
                self.db,
                self.tenant_id,
                mod,
                date_from=date_from,
                date_to=date_to,
            )
            if stats["reuse_project_count"] > 0 or stats["coverage_amount"] > 0:
                red.append(stats)
            if (
                stats["fault_count"] > 0
                or stats["ecn_count"] > 0
                or stats["pre_acceptance_loss"] > 0
                or stats["post_acceptance_loss"] > 0
            ):
                black.append(stats)

        red_sorted = sorted(
            red,
            key=lambda x: (
                x["reuse_project_count"],
                x["coverage_amount"],
                -x["fault_rate"],
            ),
            reverse=True,
        )[: max(1, min(top_n, 50))]

        black_sorted = sorted(
            black,
            key=lambda x: (
                x["pre_acceptance_loss"] + x["post_acceptance_loss"],
                x["fault_count"],
                x["ecn_count"],
            ),
            reverse=True,
        )[: max(1, min(top_n, 50))]

        for row in black_sorted:
            row["needs_upgrade"] = (
                row["fault_count"] >= 2
                or row["pre_acceptance_loss"] >= 10000
                or row["fault_rate"] >= 0.3
            )

        return {"red_list": red_sorted, "black_list": black_sorted}

    def _filtered_modules(
        self, *, category: Optional[str], department_id: Optional[int]
    ) -> List[AiStandardModule]:
        q = self.db.query(AiStandardModule).filter(
            AiStandardModule.tenant_id == self.tenant_id
        )
        if category:
            from app.services.standard_module.category import normalize_category

            q = q.filter(AiStandardModule.category == normalize_category(category))
        if department_id:
            q = q.filter(AiStandardModule.owner_dept_id == department_id)
        return q.all()

    def _is_published(self, mod: AiStandardModule) -> bool:
        if mod.current_version_id:
            return True
        cnt = (
            self.db.query(func.count(AiModuleVersion.id))
            .filter(
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == mod.id,
                AiModuleVersion.status == "RECOMMENDED",
            )
            .scalar()
            or 0
        )
        return int(cnt) > 0

    def _count_active_versions(
        self,
        mod_ids: List[int],
        date_from: Optional[date],
        date_to: Optional[date],
    ) -> int:
        if not mod_ids:
            return 0
        q = self.db.query(func.count(AiModuleVersion.id)).filter(
            AiModuleVersion.tenant_id == self.tenant_id,
            AiModuleVersion.module_id.in_(mod_ids),
            AiModuleVersion.status.in_(["RECOMMENDED", "REVIEWED"]),
        )
        q = apply_created_range(q, AiModuleVersion, date_from, date_to)
        return int(q.scalar() or 0)

    def _modules_reused_in_projects(
        self,
        mod_ids: List[int],
        date_from: Optional[date],
        date_to: Optional[date],
    ) -> Set[int]:
        if not mod_ids:
            return set()
        q = self.db.query(ModuleUsage.module_id).filter(
            ModuleUsage.tenant_id == self.tenant_id,
            ModuleUsage.module_id.in_(mod_ids),
            ModuleUsage.project_id.isnot(None),
        )
        q = apply_created_range(q, ModuleUsage, date_from, date_to)
        return {int(r[0]) for r in q.distinct().all() if r[0]}

    def _projects_in_scope(
        self,
        *,
        department_id: Optional[int],
        date_from: Optional[date],
        date_to: Optional[date],
    ) -> List[Project]:
        q = self.db.query(Project).filter(Project.tenant_id == self.tenant_id)
        if department_id:
            q = q.filter(Project.dept_id == department_id)
        # 时间：优先合同日，否则创建时间
        if date_from or date_to:
            projects = q.all()
            return [
                p
                for p in projects
                if self._project_in_date_range(p, date_from, date_to)
            ]
        return q.all()

    @staticmethod
    def _project_in_date_range(
        project: Project, date_from: Optional[date], date_to: Optional[date]
    ) -> bool:
        anchor = project.contract_date
        if not anchor and project.created_at:
            anchor = (
                project.created_at.date()
                if isinstance(project.created_at, datetime)
                else project.created_at
            )
        if not anchor:
            return True
        if date_from and anchor < date_from:
            return False
        if date_to and anchor > date_to:
            return False
        return True

    def _project_reuse_metrics(
        self, project: Project, *, category: Optional[str]
    ) -> Dict[str, Any]:
        usages_q = self.db.query(ModuleUsage).filter(
            ModuleUsage.tenant_id == self.tenant_id,
            ModuleUsage.project_id == project.id,
        )
        usages = usages_q.all()
        if category:
            from app.services.standard_module.category import normalize_category

            cat = normalize_category(category)
            filtered = []
            for u in usages:
                if not u.module_id:
                    filtered.append(u)
                    continue
                mod = (
                    self.db.query(AiStandardModule)
                    .filter(AiStandardModule.id == u.module_id)
                    .first()
                )
                if mod and mod.category == cat:
                    filtered.append(u)
            usages = filtered

        total = len(usages)
        reused = sum(
            1
            for u in usages
            if u.module_id
            and (u.decision or "").upper() not in {"NON_REUSE", "CUSTOM", "拒绝复用"}
        )
        reuse_rate = (reused / total) if total else 0.0
        margin = self._project_margin_rate(project)
        ecn_count = self._project_ecn_count(project.id)
        design_h, debug_h = self._project_labor_hours(project.id)
        on_time = self._project_on_time(project)

        return {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "usage_count": total,
            "reuse_count": reused,
            "reuse_rate": round(reuse_rate, 4),
            "gross_margin_rate": margin,
            "ecn_count": ecn_count,
            "design_hours": design_h,
            "debug_hours": debug_h,
            "on_time": on_time,
            "contract_amount": float(project.contract_amount or 0),
        }

    def _aggregate_project_bucket(self, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not rows:
            return {
                "avg_gross_margin_rate": 0.0,
                "avg_ecn_count": 0.0,
                "avg_design_hours": 0.0,
                "avg_debug_hours": 0.0,
                "on_time_rate": 0.0,
                "project_count": 0,
            }
        n = len(rows)
        on_time_known = [r for r in rows if r["on_time"] is not None]
        return {
            "avg_gross_margin_rate": round(
                sum(r["gross_margin_rate"] for r in rows) / n, 4
            ),
            "avg_ecn_count": round(sum(r["ecn_count"] for r in rows) / n, 2),
            "avg_design_hours": round(sum(r["design_hours"] for r in rows) / n, 2),
            "avg_debug_hours": round(sum(r["debug_hours"] for r in rows) / n, 2),
            "on_time_rate": (
                round(
                    sum(1 for r in on_time_known if r["on_time"]) / len(on_time_known),
                    4,
                )
                if on_time_known
                else 0.0
            ),
            "project_count": n,
        }

    def _project_margin_rate(self, project: Project) -> float:
        try:
            from app.services.project_profit_accounting import calculate_project_profit

            result = calculate_project_profit(
                self.db, project.id, self.tenant_id
            )
            # 核算服务返回百分点（如 40.0）；看板统一为 0–1 小数
            return float(result.get("gross_margin_rate") or 0) / 100.0
        except Exception:  # noqa: BLE001 - 测试/缺表时回退合同口径
            contract = Decimal(str(project.contract_amount or 0))
            cost = Decimal(str(project.actual_cost or 0))
            if contract <= 0:
                return 0.0
            return float(((contract - cost) / contract).quantize(Decimal("0.0001")))

    def _project_ecn_count(self, project_id: int) -> int:
        try:
            from app.modules.ecn.models.core import Ecn

            cnt = (
                self.db.query(func.count(Ecn.id))
                .filter(
                    Ecn.project_id == project_id,
                    (Ecn.tenant_id == self.tenant_id) | (Ecn.tenant_id.is_(None)),
                )
                .scalar()
            )
            return int(cnt or 0)
        except Exception:  # noqa: BLE001
            # 回退：按模块问题链接统计该项目用法关联的 ECN
            usage_ids = [
                u.id
                for u in self.db.query(ModuleUsage.id)
                .filter(
                    ModuleUsage.tenant_id == self.tenant_id,
                    ModuleUsage.project_id == project_id,
                )
                .all()
            ]
            if not usage_ids:
                return 0
            cnt = (
                self.db.query(func.count(ModuleIssueLink.id))
                .filter(
                    ModuleIssueLink.tenant_id == self.tenant_id,
                    ModuleIssueLink.source_type == "ECN",
                    ModuleIssueLink.module_usage_id.in_(usage_ids),
                )
                .scalar()
            )
            return int(cnt or 0)

    def _project_labor_hours(self, project_id: int) -> Tuple[float, float]:
        design = Decimal("0")
        debug = Decimal("0")
        try:
            from app.models.timesheet import Timesheet

            rows = (
                self.db.query(Timesheet)
                .filter(
                    Timesheet.project_id == project_id,
                    (Timesheet.tenant_id == self.tenant_id)
                    | (Timesheet.tenant_id.is_(None)),
                )
                .all()
            )
            for row in rows:
                hours = Decimal(str(row.hours or 0))
                text = f"{row.task_name or ''} {row.work_content or ''}".lower()
                if any(k in text for k in ("调试", "debug", "装配", "试机")):
                    debug += hours
                elif any(k in text for k in ("设计", "design", "图纸", "方案")):
                    design += hours
                else:
                    design += hours * Decimal("0.6")
                    debug += hours * Decimal("0.4")
        except Exception:  # noqa: BLE001
            pass
        return float(design), float(debug)

    @staticmethod
    def _project_on_time(project: Project) -> Optional[bool]:
        if not project.planned_end_date or not project.actual_end_date:
            return None
        return project.actual_end_date <= project.planned_end_date
