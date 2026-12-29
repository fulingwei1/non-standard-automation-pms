# -*- coding: utf-8 -*-
"""现场调试工时与差旅费用归集。"""

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.core.state_machine.exceptions import (
    InvalidStateTransitionError,
    StateMachineValidationError,
)
from app.core.state_machine.field_task import transition_field_task_status
from app.models.field_commissioning import FieldTask, FieldTimeExpense
from app.models.project import ProjectCost
from app.schemas.field_commissioning import TimeExpenseCreate
from app.services.field_commissioning.constants import DEFAULT_HOURLY_RATE
from app.services.project_profit_accounting.collection_hook import (
    redirect_or_keep_project_cost,
)


class FieldExpenseService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _get_task(self, task_id: int) -> FieldTask:
        task = (
            self.db.query(FieldTask)
            .filter(FieldTask.id == task_id, FieldTask.tenant_id == self.tenant_id)
            .first()
        )
        if not task:
            raise ValueError("现场调试任务不存在")
        if not task.project_id:
            raise ValueError("任务未关联项目，无法归集成本")
        return task

    def _hourly_rate(
        self, user_id: Optional[int], work_date: Optional[date] = None
    ) -> Decimal:
        effective_date = work_date or date.today()
        if not user_id:
            return Decimal(str(DEFAULT_HOURLY_RATE))
        try:
            from app.services.hourly_rate_service import HourlyRateService

            rate = HourlyRateService.get_user_hourly_rate(
                self.db, user_id, work_date=effective_date
            )
            if rate is None:
                return Decimal(str(DEFAULT_HOURLY_RATE))
            return Decimal(str(rate))
        except Exception:
            return Decimal(str(DEFAULT_HOURLY_RATE))

    def create_expense(
        self, task_id: int, data: TimeExpenseCreate, created_by: int
    ) -> FieldTimeExpense:
        task = self._get_task(task_id)
        labor_hours = data.labor_hours or Decimal("0")
        transport = data.travel_transport or Decimal("0")
        lodging = data.travel_lodging or Decimal("0")
        allowance = data.travel_allowance or Decimal("0")
        other = data.travel_other or Decimal("0")

        for name, amount in (
            ("工时", labor_hours),
            ("交通费", transport),
            ("住宿费", lodging),
            ("补贴", allowance),
            ("其他差旅", other),
        ):
            if amount < 0:
                raise ValueError(f"{name}不能为负数")

        total_travel = transport + lodging + allowance + other
        labor_amount = (
            labor_hours * self._hourly_rate(created_by, work_date=data.expense_date)
        ).quantize(Decimal("0.01"))

        if labor_hours <= 0 and total_travel <= 0:
            raise ValueError("请至少填报工时或差旅费用")

        expense = FieldTimeExpense(
            tenant_id=self.tenant_id,
            task_id=task.id,
            project_id=task.project_id,
            expense_date=data.expense_date,
            labor_hours=labor_hours,
            travel_transport=transport,
            travel_lodging=lodging,
            travel_allowance=allowance,
            travel_other=other,
            total_travel_amount=total_travel,
            labor_cost_amount=labor_amount,
            remark=data.remark,
            created_by=created_by,
            period_expense_routed=False,
        )
        self.db.add(expense)
        self.db.flush()

        # 工时成本归集
        if labor_amount > 0:
            self._post_cost(
                expense,
                task,
                amount=labor_amount,
                cost_type="LABOR",
                cost_category="FIELD_COMMISSIONING_LABOR",
                source_type="FIELD_LABOR",
                description=f"现场调试工时 {labor_hours}h / {task.task_no}",
                created_by=created_by,
            )

        # 差旅成本归集
        if total_travel > 0:
            self._post_cost(
                expense,
                task,
                amount=total_travel,
                cost_type="TRAVEL",
                cost_category="FIELD_COMMISSIONING_TRAVEL",
                source_type="FIELD_TRAVEL",
                description=f"现场调试差旅 / {task.task_no}",
                created_by=created_by,
            )

        if task.status == "pending":
            try:
                transition_field_task_status(self.db, task, "in_progress")
            except (InvalidStateTransitionError, StateMachineValidationError) as exc:
                raise ValueError(str(exc)) from exc
        self.db.commit()
        self.db.refresh(expense)
        return expense

    def _post_cost(
        self,
        expense: FieldTimeExpense,
        task: FieldTask,
        *,
        amount: Decimal,
        cost_type: str,
        cost_category: str,
        source_type: str,
        description: str,
        created_by: int,
    ) -> None:
        routed = redirect_or_keep_project_cost(
            self.db,
            project_id=task.project_id,
            cost_date=expense.expense_date,
            cost_type=cost_type,
            amount=amount,
            cost_category=cost_category,
            source_module="FIELD_COMMISSIONING",
            source_type=source_type,
            source_id=expense.id,
            source_no=task.task_no,
            description=description,
            created_by=created_by,
        )
        if routed.get("routed"):
            expense.period_expense_routed = True
            return

        cost = ProjectCost(
            tenant_id=self.tenant_id,
            project_id=task.project_id,
            machine_id=task.machine_id,
            cost_type=cost_type,
            cost_category=cost_category,
            cost_basis="ACTUAL",
            source_module="FIELD_COMMISSIONING",
            source_type=source_type,
            source_id=expense.id,
            source_no=task.task_no,
            amount=amount,
            cost_date=expense.expense_date,
            description=description,
            created_by=created_by,
        )
        self.db.add(cost)
        self.db.flush()
        expense.project_cost_id = cost.id
