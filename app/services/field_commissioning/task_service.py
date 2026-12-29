# -*- coding: utf-8 -*-
"""现场调试任务与检查清单服务。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core.state_machine.exceptions import (
    InvalidStateTransitionError,
    StateMachineValidationError,
)
from app.core.state_machine.field_task import transition_field_task_status
from app.models.field_commissioning import FieldChecklistItem, FieldTask, FieldTimeExpense
from app.models.project import Machine, Project
from app.schemas.field_commissioning import (
    ChecklistItemCreate,
    ChecklistItemUpdate,
    TaskCreate,
    TaskUpdate,
)
from app.services.field_commissioning.constants import (
    BUDGET_WARN_RATIO,
    CHECK_RESULT_STATUSES,
    DEFAULT_CHECKLIST,
    PHASES,
    TASK_STATUSES,
)
from app.utils.number_generator import generate_sequential_no


class FieldTaskService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_tasks(
        self,
        *,
        project_id: Optional[int] = None,
        status: Optional[str] = None,
        phase: Optional[str] = None,
        assigned_user_id: Optional[int] = None,
        keyword: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[FieldTask], int]:
        query = self.db.query(FieldTask).filter(FieldTask.tenant_id == self.tenant_id)
        if project_id:
            query = query.filter(FieldTask.project_id == project_id)
        if status:
            query = query.filter(FieldTask.status == status)
        if phase:
            query = query.filter(FieldTask.phase == phase)
        if assigned_user_id:
            query = query.filter(FieldTask.assigned_user_id == assigned_user_id)
        query = apply_keyword_filter(
            query,
            FieldTask,
            keyword,
            ["task_no", "customer_name", "project_name", "address", "assigned_to"],
        )
        query = query.order_by(FieldTask.scheduled_date.asc(), FieldTask.id.desc())
        total = query.count()
        rows = apply_pagination(query, offset, limit).all()
        return rows, total

    def get_task(self, task_id: int) -> FieldTask:
        task = (
            self.db.query(FieldTask)
            .filter(FieldTask.id == task_id, FieldTask.tenant_id == self.tenant_id)
            .first()
        )
        if not task:
            raise ValueError("现场调试任务不存在")
        return task

    def create_task(self, data: TaskCreate, created_by: int) -> FieldTask:
        if data.phase not in PHASES:
            raise ValueError("phase 必须是 FAT/SAT/FIELD")

        project_name = data.project_name
        if data.project_id:
            project = (
                self.db.query(Project)
                .filter(Project.id == data.project_id, Project.tenant_id == self.tenant_id)
                .first()
            )
            if not project:
                raise ValueError("项目不存在或不属于当前租户")
            project_name = project_name or project.project_name
            if data.machine_id:
                machine = (
                    self.db.query(Machine)
                    .filter(
                        Machine.id == data.machine_id,
                        Machine.project_id == data.project_id,
                    )
                    .first()
                )
                if not machine:
                    raise ValueError("机台不存在或不属于该项目")

        task_no = generate_sequential_no(
            self.db,
            FieldTask,
            "task_no",
            f"FC{data.phase}",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
            tenant_id=self.tenant_id,
        )
        task = FieldTask(
            tenant_id=self.tenant_id,
            task_no=task_no,
            customer_name=data.customer_name,
            project_name=project_name or data.customer_name,
            project_id=data.project_id,
            machine_id=data.machine_id,
            phase=data.phase,
            address=data.address,
            status="pending",
            assigned_to=data.assigned_to,
            assigned_user_id=data.assigned_user_id,
            scheduled_date=data.scheduled_date,
            progress=0,
            labor_budget_hours=data.labor_budget_hours or Decimal("0"),
            travel_budget_amount=data.travel_budget_amount or Decimal("0"),
            created_by=created_by,
        )
        self.db.add(task)
        self.db.flush()

        items = data.checklist_items or [
            ChecklistItemCreate(item_code=c, item_name=n, item_group=g, sort_order=i)
            for i, (c, n, g) in enumerate(
                DEFAULT_CHECKLIST.get(data.phase, DEFAULT_CHECKLIST["FIELD"])
            )
        ]
        for item in items:
            self.db.add(
                FieldChecklistItem(
                    tenant_id=self.tenant_id,
                    task_id=task.id,
                    item_code=item.item_code,
                    item_name=item.item_name,
                    item_group=item.item_group or "GENERAL",
                    result_status="PENDING",
                    sort_order=item.sort_order,
                )
            )
        self.db.commit()
        self.db.refresh(task)
        return task

    def update_task(self, task_id: int, data: TaskUpdate) -> FieldTask:
        task = self.get_task(task_id)
        payload = data.model_dump(exclude_unset=True)
        requested_status = payload.pop("status", None)

        for key, value in payload.items():
            setattr(task, key, value)

        if requested_status is not None:
            if requested_status not in TASK_STATUSES:
                raise ValueError(f"非法任务状态: {requested_status}")
            self._apply_status_transition(task, requested_status)
        elif task.progress == 100 and task.status not in ("completed", "cancelled"):
            # 进度达 100% 且未显式改状态时，经状态机推进到 completed
            self._apply_status_transition(task, "completed")

        self.db.commit()
        self.db.refresh(task)
        return task

    def update_checklist_item(
        self, item_id: int, data: ChecklistItemUpdate, checked_by: int
    ) -> FieldChecklistItem:
        item = (
            self.db.query(FieldChecklistItem)
            .filter(
                FieldChecklistItem.id == item_id,
                FieldChecklistItem.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not item:
            raise ValueError("检查项不存在")
        if data.result_status not in CHECK_RESULT_STATUSES:
            raise ValueError("result_status 无效")

        item.result_status = data.result_status
        if data.photo_urls is not None:
            item.photo_urls = data.photo_urls
        if data.remark is not None:
            item.remark = data.remark
        if data.signed_by is not None:
            item.signed_by = data.signed_by
            item.is_signed = True
            item.signed_at = datetime.now()
        if data.is_signed is not None:
            item.is_signed = data.is_signed
            if data.is_signed and not item.signed_at:
                item.signed_at = datetime.now()
        item.checked_by = checked_by
        item.checked_at = datetime.now()

        task = self.get_task(item.task_id)
        self._ensure_in_progress(task)
        self._refresh_progress(task)
        self.db.commit()
        self.db.refresh(item)
        return item

    def budget_summary(self, task: FieldTask) -> dict:
        rows = (
            self.db.query(FieldTimeExpense)
            .filter(
                FieldTimeExpense.task_id == task.id,
                FieldTimeExpense.tenant_id == self.tenant_id,
            )
            .all()
        )
        labor_hours = sum((r.labor_hours or Decimal("0")) for r in rows)
        travel_amount = sum((r.total_travel_amount or Decimal("0")) for r in rows)
        labor_budget = task.labor_budget_hours or Decimal("0")
        travel_budget = task.travel_budget_amount or Decimal("0")

        def _level(actual: Decimal, budget: Decimal) -> str:
            if budget <= 0:
                return "NONE" if actual <= 0 else "WARN"
            ratio = float(actual / budget)
            if ratio >= 1.0:
                return "RED"
            if ratio >= BUDGET_WARN_RATIO:
                return "YELLOW"
            return "GREEN"

        return {
            "labor_hours_actual": float(labor_hours),
            "labor_hours_budget": float(labor_budget),
            "travel_amount_actual": float(travel_amount),
            "travel_amount_budget": float(travel_budget),
            "labor_light": _level(labor_hours, labor_budget),
            "travel_light": _level(travel_amount, travel_budget),
            "overall_light": max(
                [_level(labor_hours, labor_budget), _level(travel_amount, travel_budget)],
                key=lambda x: {"NONE": 0, "GREEN": 1, "YELLOW": 2, "RED": 3}.get(x, 0),
            ),
        }

    def dashboard(self) -> dict:
        today = datetime.now().date()
        status_rows = (
            self.db.query(FieldTask.status, func.count(FieldTask.id))
            .filter(FieldTask.tenant_id == self.tenant_id)
            .group_by(FieldTask.status)
            .all()
        )
        status_counts = {status or "pending": count for status, count in status_rows}
        today_tasks = (
            self.db.query(func.count(FieldTask.id))
            .filter(
                FieldTask.tenant_id == self.tenant_id,
                FieldTask.scheduled_date == today,
            )
            .scalar()
            or 0
        )
        return {
            "today_tasks": today_tasks,
            "pending": status_counts.get("pending", 0),
            "in_progress": status_counts.get("in_progress", 0),
            "completed": status_counts.get("completed", 0),
            "cancelled": status_counts.get("cancelled", 0),
            "date": today.isoformat(),
        }

    def _refresh_progress(self, task: FieldTask) -> None:
        items = list(task.checklist_items or [])
        if not items:
            return
        done = sum(1 for i in items if i.result_status in ("PASS", "FAIL", "RECTIFYING"))
        task.progress = int(round(100 * done / len(items)))

    def _ensure_in_progress(self, task: FieldTask) -> None:
        if task.status == "pending":
            self._apply_status_transition(task, "in_progress")

    def _apply_status_transition(
        self,
        task: FieldTask,
        target_status: str,
        *,
        completion_time: Optional[datetime] = None,
    ) -> None:
        try:
            transition_field_task_status(
                self.db,
                task,
                target_status,
                completion_time=completion_time,
            )
        except (InvalidStateTransitionError, StateMachineValidationError) as exc:
            raise ValueError(str(exc)) from exc
