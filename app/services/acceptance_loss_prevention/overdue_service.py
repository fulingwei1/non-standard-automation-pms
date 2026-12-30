# -*- coding: utf-8 -*-
"""超期未验收 / 视同验收催签台账。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.acceptance_loss_prevention import (
    AcceptanceReminderLog,
    ProjectAcceptanceTerms,
)
from app.models.project.core import Project
from app.schemas.acceptance_loss_prevention import ReminderCreate
from app.services.acceptance_loss_prevention.config_service import (
    AcceptanceLossConfigService,
)
from app.services.acceptance_loss_prevention.constants import (
    REMINDER_APPROACHING,
    REMINDER_DEEMED,
    REMINDER_OVERDUE,
)


class OverdueAcceptanceService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _has_final_acceptance(self, project_id: int) -> bool:
        row = (
            self.db.query(AcceptanceOrder.id)
            .filter(
                AcceptanceOrder.project_id == project_id,
                AcceptanceOrder.acceptance_type == "FINAL",
                AcceptanceOrder.status == "COMPLETED",
                AcceptanceOrder.overall_result == "PASSED",
            )
            .first()
        )
        return bool(row)

    def _baseline(self, terms: Optional[ProjectAcceptanceTerms], project: Project):
        if terms and terms.trial_production_date:
            return terms.trial_production_date, "TRIAL_PRODUCTION"
        if terms and terms.equipment_arrival_date:
            return terms.equipment_arrival_date, "ARRIVAL"
        # 回退：项目实际开始/计划开始
        if getattr(project, "actual_start_date", None):
            return project.actual_start_date, "ACTUAL_START"
        if getattr(project, "planned_start_date", None):
            return project.planned_start_date, "PLANNED_START"
        return None, None

    def evaluate_project(self, project: Project) -> Optional[Dict[str, Any]]:
        if self._has_final_acceptance(project.id):
            return None

        terms = (
            self.db.query(ProjectAcceptanceTerms)
            .filter(
                ProjectAcceptanceTerms.tenant_id == self.tenant_id,
                ProjectAcceptanceTerms.project_id == project.id,
            )
            .first()
        )
        cfg = AcceptanceLossConfigService(
            self.db, self.tenant_id
        ).get_or_create_tenant_config()

        cycle = None
        deemed = None
        if terms and terms.acceptance_cycle_days is not None:
            cycle = terms.acceptance_cycle_days
        elif cfg.default_acceptance_cycle_days is not None:
            cycle = cfg.default_acceptance_cycle_days
        if terms and terms.deemed_acceptance_trigger_days is not None:
            deemed = terms.deemed_acceptance_trigger_days
        elif cfg.default_deemed_acceptance_trigger_days is not None:
            deemed = cfg.default_deemed_acceptance_trigger_days

        baseline_date, baseline_type = self._baseline(terms, project)
        if not baseline_date:
            return None

        days = (date.today() - baseline_date).days
        if days < 0:
            days = 0

        risk = "MEDIUM"
        status_label = "ON_TRACK"
        if deemed is not None and days >= deemed:
            risk = "CRITICAL"
            status_label = "DEEMED_TRIGGERED"
        elif cycle is not None and days >= cycle:
            risk = "HIGH"
            status_label = "OVERDUE"
        elif cycle is not None and days >= max(cycle - 7, 0):
            risk = "MEDIUM"
            status_label = "APPROACHING"
        else:
            # 无周期配置但已运行较久：仅提示
            if cycle is None and deemed is None and days >= 30:
                risk = "MEDIUM"
                status_label = "WATCH"
            else:
                return {
                    "project_id": project.id,
                    "project_code": project.project_code,
                    "project_name": project.project_name,
                    "baseline_date": baseline_date.isoformat(),
                    "baseline_type": baseline_type,
                    "days_running": days,
                    "acceptance_cycle_days": cycle,
                    "deemed_acceptance_trigger_days": deemed,
                    "risk_level": "LOW",
                    "status_label": "ON_TRACK",
                    "has_final_acceptance": False,
                    "deemed_acceptance_clause": (
                        terms.deemed_acceptance_clause if terms else None
                    ),
                    "reminder_count": self._reminder_count(project.id),
                }

        return {
            "project_id": project.id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "baseline_date": baseline_date.isoformat(),
            "baseline_type": baseline_type,
            "days_running": days,
            "acceptance_cycle_days": cycle,
            "deemed_acceptance_trigger_days": deemed,
            "risk_level": risk,
            "status_label": status_label,
            "has_final_acceptance": False,
            "deemed_acceptance_clause": (
                terms.deemed_acceptance_clause if terms else None
            ),
            "reminder_count": self._reminder_count(project.id),
        }

    def ledger(
        self, *, risk_only: bool = True, limit: int = 100
    ) -> List[Dict[str, Any]]:
        projects = (
            self.db.query(Project)
            .filter(Project.tenant_id == self.tenant_id)
            .order_by(Project.id.desc())
            .limit(500)
            .all()
        )
        items: List[Dict[str, Any]] = []
        for project in projects:
            row = self.evaluate_project(project)
            if not row:
                continue
            if risk_only and row["status_label"] in {"ON_TRACK"}:
                continue
            items.append(row)
            if len(items) >= limit:
                break
        # 风险高的优先
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        items.sort(key=lambda x: (order.get(x["risk_level"], 9), -x["days_running"]))
        return items

    def create_reminder(
        self, data: ReminderCreate, created_by: int
    ) -> AcceptanceReminderLog:
        project = (
            self.db.query(Project)
            .filter(Project.id == data.project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")

        evaluated = self.evaluate_project(project) or {
            "days_running": 0,
            "risk_level": "HIGH",
            "status_label": "OVERDUE",
            "baseline_date": None,
            "acceptance_cycle_days": None,
            "deemed_acceptance_trigger_days": None,
            "deemed_acceptance_clause": None,
        }
        reminder_type = (data.reminder_type or REMINDER_OVERDUE).upper()
        if evaluated.get("status_label") == "DEEMED_TRIGGERED":
            reminder_type = REMINDER_DEEMED
        elif evaluated.get("status_label") == "APPROACHING":
            reminder_type = REMINDER_APPROACHING

        summary = self._build_summary(project, evaluated, reminder_type)
        row = AcceptanceReminderLog(
            tenant_id=self.tenant_id,
            project_id=project.id,
            machine_id=data.machine_id,
            reminder_type=reminder_type,
            days_running=evaluated.get("days_running"),
            risk_level=evaluated.get("risk_level") or "HIGH",
            summary_text=summary,
            action_note=data.action_note,
            created_by=created_by,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_reminders(self, project_id: Optional[int] = None) -> List[Dict[str, Any]]:
        q = self.db.query(AcceptanceReminderLog).filter(
            AcceptanceReminderLog.tenant_id == self.tenant_id
        )
        if project_id:
            q = q.filter(AcceptanceReminderLog.project_id == project_id)
        rows = q.order_by(AcceptanceReminderLog.id.desc()).limit(200).all()
        return [
            {
                "id": r.id,
                "project_id": r.project_id,
                "machine_id": r.machine_id,
                "reminder_type": r.reminder_type,
                "days_running": r.days_running,
                "risk_level": r.risk_level,
                "summary_text": r.summary_text,
                "action_note": r.action_note,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    def _reminder_count(self, project_id: int) -> int:
        return (
            self.db.query(AcceptanceReminderLog.id)
            .filter(
                AcceptanceReminderLog.tenant_id == self.tenant_id,
                AcceptanceReminderLog.project_id == project_id,
            )
            .count()
        )

    def _build_summary(
        self, project: Project, evaluated: Dict[str, Any], reminder_type: str
    ) -> str:
        days = evaluated.get("days_running") or 0
        cycle = evaluated.get("acceptance_cycle_days")
        deemed = evaluated.get("deemed_acceptance_trigger_days")
        clause = evaluated.get("deemed_acceptance_clause") or "（合同视同验收条款待补充）"
        baseline = evaluated.get("baseline_date") or "未知"
        lines = [
            f"【催签摘要】项目 {project.project_code} {project.project_name}",
            f"基准日（到场/试产）: {baseline}，已运行 {days} 天。",
        ]
        if cycle is not None:
            lines.append(f"合同约定验收周期: {cycle} 天。")
        if deemed is not None:
            lines.append(f"视同验收触发天数: {deemed} 天。")
        if reminder_type == REMINDER_DEEMED:
            lines.append(f"已达视同验收条件。条款说明: {clause}")
            lines.append("请销售/项目总监尽快完成终验签字或启动视同验收确认。")
        elif reminder_type == REMINDER_APPROACHING:
            lines.append("临近合同验收周期，请提前提醒客户安排终验。")
        else:
            lines.append("已超期未签终验单，请发函催签并登记跟进结果。")
        lines.append("（本摘要仅写入台账，不会自动外发邮件或消息）")
        return "\n".join(lines)
