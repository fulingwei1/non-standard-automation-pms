# -*- coding: utf-8 -*-
"""现场调试成本烧钱预警与止损红线。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.acceptance_loss_prevention import (
    FieldCommissioningBurnAlert,
    FieldStandbyRecord,
)
from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.field_commissioning import FieldIssue, FieldTask, FieldTimeExpense
from app.models.project import ProjectCost
from app.models.project.core import Project
from app.services.acceptance_loss_prevention.config_service import (
    AcceptanceLossConfigService,
)
from app.services.acceptance_loss_prevention.constants import (
    ALERT_ACKNOWLEDGED,
    ALERT_OPEN,
    ALERT_RED,
    ALERT_RESOLVED,
    ALERT_YELLOW,
    DEFAULT_FIELD_BUDGET_RATIO,
    STANDBY_CONFIRMED,
)
from app.services.field_commissioning.constants import DEFAULT_HOURLY_RATE
from app.services.presale_budget_baseline.categories import money


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_decimal_safe(value) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


class FieldBurnAlertService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def resolve_field_budget(self, project_id: int) -> Dict[str, Any]:
        """优先分项预算 FIELD_SERVICE，其次任务预算合计，再次总预算占比。"""
        budget = (
            self.db.query(ProjectBudget)
            .filter(
                ProjectBudget.project_id == project_id,
                or_(
                    ProjectBudget.is_initiation_baseline.is_(True),
                    ProjectBudget.status == "APPROVED",
                ),
            )
            .order_by(
                ProjectBudget.is_initiation_baseline.desc(),
                ProjectBudget.id.desc(),
            )
            .first()
        )
        if budget:
            items = (
                self.db.query(ProjectBudgetItem)
                .filter(ProjectBudgetItem.budget_id == budget.id)
                .all()
            )
            field_amount = Decimal("0")
            for item in items:
                cat = (item.cost_category or "").upper()
                name = (item.cost_item or "") + (item.description or "")
                if cat in {"FIELD_SERVICE", "TRAVEL", "FIELD"} or any(
                    tok in name.upper()
                    for tok in ("现场", "差旅", "驻场", "SAT", "FIELD", "TRAVEL")
                ):
                    field_amount += money(item.budget_amount)
            if field_amount > 0:
                return {
                    "budget_amount": field_amount,
                    "budget_source": "BUDGET_ITEM_FIELD_SERVICE",
                }

        task_labor = money(
            self.db.query(func.coalesce(func.sum(FieldTask.labor_budget_hours), 0))
            .filter(
                FieldTask.tenant_id == self.tenant_id,
                FieldTask.project_id == project_id,
            )
            .scalar()
        )
        task_travel = money(
            self.db.query(func.coalesce(func.sum(FieldTask.travel_budget_amount), 0))
            .filter(
                FieldTask.tenant_id == self.tenant_id,
                FieldTask.project_id == project_id,
            )
            .scalar()
        )
        task_budget = (
            task_labor * Decimal(str(DEFAULT_HOURLY_RATE)) + task_travel
        ).quantize(Decimal("0.01"))
        if task_budget > 0:
            return {
                "budget_amount": task_budget,
                "budget_source": "TASK_BUDGET",
            }

        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        total = money(getattr(project, "budget_amount", 0) if project else 0)
        ratio_budget = (total * Decimal(str(DEFAULT_FIELD_BUDGET_RATIO))).quantize(
            Decimal("0.01")
        )
        return {
            "budget_amount": ratio_budget,
            "budget_source": "PROJECT_RATIO",
        }

    def calc_actual_field_cost(self, project_id: int) -> Decimal:
        expense_labor = money(
            self.db.query(func.coalesce(func.sum(FieldTimeExpense.labor_cost_amount), 0))
            .filter(
                FieldTimeExpense.tenant_id == self.tenant_id,
                FieldTimeExpense.project_id == project_id,
                FieldTimeExpense.period_expense_routed.is_(False),
            )
            .scalar()
        )
        expense_travel = money(
            self.db.query(
                func.coalesce(func.sum(FieldTimeExpense.total_travel_amount), 0)
            )
            .filter(
                FieldTimeExpense.tenant_id == self.tenant_id,
                FieldTimeExpense.project_id == project_id,
                FieldTimeExpense.period_expense_routed.is_(False),
            )
            .scalar()
        )
        # 已确认窝工差旅+工时（客户原因，计入烧钱实际但不计入内部超支剥离展示）
        standby_travel = money(
            self.db.query(
                func.coalesce(func.sum(FieldStandbyRecord.travel_expense_amount), 0)
            )
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
                FieldStandbyRecord.period_expense_routed.is_(False),
            )
            .scalar()
        )
        standby_hours = money(
            self.db.query(func.coalesce(func.sum(FieldStandbyRecord.standby_hours), 0))
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
                FieldStandbyRecord.period_expense_routed.is_(False),
            )
            .scalar()
        )
        standby_labor = (
            standby_hours * Decimal(str(DEFAULT_HOURLY_RATE))
        ).quantize(Decimal("0.01"))
        return (expense_labor + expense_travel + standby_travel + standby_labor).quantize(
            Decimal("0.01")
        )

    def customer_standby_ratio(self, project_id: int, actual: Decimal) -> Decimal:
        if actual <= 0:
            return Decimal("0")
        standby_hours = money(
            self.db.query(func.coalesce(func.sum(FieldStandbyRecord.standby_hours), 0))
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
            )
            .scalar()
        )
        standby_travel = money(
            self.db.query(
                func.coalesce(func.sum(FieldStandbyRecord.travel_expense_amount), 0)
            )
            .filter(
                FieldStandbyRecord.tenant_id == self.tenant_id,
                FieldStandbyRecord.project_id == project_id,
                FieldStandbyRecord.status == STANDBY_CONFIRMED,
            )
            .scalar()
        )
        standby_cost = (
            standby_hours * Decimal(str(DEFAULT_HOURLY_RATE)) + standby_travel
        ).quantize(Decimal("0.01"))
        return ((standby_cost / actual) * Decimal("100")).quantize(Decimal("0.01"))

    def open_issue_count(self, project_id: int) -> int:
        return (
            self.db.query(func.count(FieldIssue.id))
            .join(FieldTask, FieldTask.id == FieldIssue.task_id)
            .filter(
                FieldTask.tenant_id == self.tenant_id,
                FieldTask.project_id == project_id,
                FieldIssue.status.in_(["open", "in_progress"]),
            )
            .scalar()
            or 0
        )

    def evaluate_project(self, project_id: int) -> Dict[str, Any]:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")

        cfg = AcceptanceLossConfigService(
            self.db, self.tenant_id
        ).get_or_create_tenant_config()
        yellow = float(cfg.burn_yellow_pct or 80)
        red = float(cfg.burn_red_pct or 100)

        budget_info = self.resolve_field_budget(project_id)
        budget_amount = money(budget_info["budget_amount"])
        actual = self.calc_actual_field_cost(project_id)
        burn_rate = (
            ((actual / budget_amount) * Decimal("100")).quantize(Decimal("0.01"))
            if budget_amount > 0
            else Decimal("0")
        )
        predicted = max(actual - budget_amount, Decimal("0")).quantize(Decimal("0.01"))
        standby_ratio = self.customer_standby_ratio(project_id, actual)
        issues = self.open_issue_count(project_id)

        alert_level = None
        rate = float(burn_rate)
        if budget_amount > 0 and rate >= red:
            alert_level = ALERT_RED
        elif budget_amount > 0 and rate >= yellow:
            alert_level = ALERT_YELLOW

        alert_row = None
        if alert_level:
            alert_row = self._upsert_alert(
                project_id=project_id,
                alert_level=alert_level,
                burn_rate=burn_rate,
                budget_amount=budget_amount,
                actual_amount=actual,
                predicted_overrun=predicted,
                standby_ratio=standby_ratio,
                open_issue_count=issues,
                budget_source=budget_info["budget_source"],
            )

        return {
            "project_id": project_id,
            "project_code": project.project_code,
            "project_name": project.project_name,
            "burn_rate_pct": float(burn_rate),
            "alert_level": alert_level,
            "budget_amount": float(budget_amount),
            "actual_amount": float(actual),
            "predicted_overrun": float(predicted),
            "customer_standby_ratio_pct": float(standby_ratio),
            "open_issue_count": issues,
            "budget_source": budget_info["budget_source"],
            "thresholds": {"yellow": yellow, "red": red},
            "alert_id": alert_row.id if alert_row else None,
            "alert_status": alert_row.status if alert_row else None,
        }

    def dashboard(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        projects = (
            self.db.query(Project)
            .filter(Project.tenant_id == self.tenant_id)
            .order_by(Project.id.desc())
            .limit(200)
            .all()
        )
        items = []
        for project in projects:
            # 仅评估有现场任务或窝工记录的项目
            has_field = (
                self.db.query(FieldTask.id)
                .filter(
                    FieldTask.tenant_id == self.tenant_id,
                    FieldTask.project_id == project.id,
                )
                .first()
                or self.db.query(FieldStandbyRecord.id)
                .filter(
                    FieldStandbyRecord.tenant_id == self.tenant_id,
                    FieldStandbyRecord.project_id == project.id,
                )
                .first()
                or self.db.query(ProjectCost.id)
                .filter(
                    ProjectCost.tenant_id == self.tenant_id,
                    ProjectCost.project_id == project.id,
                    ProjectCost.source_module == "FIELD_COMMISSIONING",
                )
                .first()
            )
            if not has_field:
                continue
            result = self.evaluate_project(project.id)
            if status and result.get("alert_status") != status:
                if status == ALERT_OPEN and result.get("alert_level"):
                    pass
                elif not result.get("alert_level"):
                    continue
                else:
                    continue
            if result.get("alert_level") or result.get("actual_amount", 0) > 0:
                items.append(result)
        return items

    def handle_alert(
        self,
        alert_id: int,
        *,
        status: str,
        intervention_note: Optional[str],
        stop_loss_action: Optional[str],
        user_id: int,
    ) -> FieldCommissioningBurnAlert:
        if status not in {ALERT_ACKNOWLEDGED, ALERT_RESOLVED}:
            raise ValueError("状态仅支持 ACKNOWLEDGED / RESOLVED")
        row = (
            self.db.query(FieldCommissioningBurnAlert)
            .filter(
                FieldCommissioningBurnAlert.id == alert_id,
                FieldCommissioningBurnAlert.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise ValueError("预警记录不存在")
        row.status = status
        row.intervention_note = intervention_note
        row.stop_loss_action = stop_loss_action
        row.handled_by = user_id
        row.handled_at = _utc_now()
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _upsert_alert(self, **kwargs) -> FieldCommissioningBurnAlert:
        project_id = kwargs["project_id"]
        existing = (
            self.db.query(FieldCommissioningBurnAlert)
            .filter(
                FieldCommissioningBurnAlert.tenant_id == self.tenant_id,
                FieldCommissioningBurnAlert.project_id == project_id,
                FieldCommissioningBurnAlert.status.in_(
                    [ALERT_OPEN, ALERT_ACKNOWLEDGED]
                ),
            )
            .order_by(FieldCommissioningBurnAlert.id.desc())
            .first()
        )
        if existing:
            existing.alert_level = kwargs["alert_level"]
            existing.burn_rate_pct = kwargs["burn_rate"]
            existing.budget_amount = kwargs["budget_amount"]
            existing.actual_amount = kwargs["actual_amount"]
            existing.predicted_overrun = kwargs["predicted_overrun"]
            existing.customer_standby_ratio_pct = kwargs["standby_ratio"]
            existing.open_issue_count = kwargs["open_issue_count"]
            existing.budget_source = kwargs["budget_source"]
            # 升级到红灯时若已 ACK，保持 ACK；OPEN 保持 OPEN
            self.db.add(existing)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        resolved = (
            self.db.query(FieldCommissioningBurnAlert)
            .filter(
                FieldCommissioningBurnAlert.tenant_id == self.tenant_id,
                FieldCommissioningBurnAlert.project_id == project_id,
                FieldCommissioningBurnAlert.status == ALERT_RESOLVED,
            )
            .order_by(FieldCommissioningBurnAlert.id.desc())
            .first()
        )
        if resolved and self._resolved_still_covers(resolved, kwargs):
            return resolved

        row = FieldCommissioningBurnAlert(
            tenant_id=self.tenant_id,
            project_id=project_id,
            alert_level=kwargs["alert_level"],
            burn_rate_pct=kwargs["burn_rate"],
            budget_amount=kwargs["budget_amount"],
            actual_amount=kwargs["actual_amount"],
            predicted_overrun=kwargs["predicted_overrun"],
            customer_standby_ratio_pct=kwargs["standby_ratio"],
            open_issue_count=kwargs["open_issue_count"],
            budget_source=kwargs["budget_source"],
            status=ALERT_OPEN,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _resolved_still_covers(
        self, resolved: FieldCommissioningBurnAlert, kwargs
    ) -> bool:
        """已闭环且成本/消耗率未恶化时保持 RESOLVED，避免刷新看板立刻重开。"""
        escalated = kwargs["alert_level"] == ALERT_RED and resolved.alert_level != ALERT_RED
        actual_up = to_decimal_safe(kwargs["actual_amount"]) > to_decimal_safe(
            resolved.actual_amount
        )
        rate_up = to_decimal_safe(kwargs["burn_rate"]) > to_decimal_safe(
            resolved.burn_rate_pct
        )
        return (not escalated) and (not actual_up) and (not rate_up)
