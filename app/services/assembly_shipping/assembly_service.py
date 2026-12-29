# -*- coding: utf-8 -*-
"""车间装配与厂内联调进度服务。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.assembly_shipping import AssemblyBlocker, AssemblyCommissioningTask
from app.models.project import Machine, Project
from app.schemas.assembly_shipping import (
    AssemblyAdvanceRequest,
    AssemblyTaskCreate,
    AssemblyTaskUpdate,
    BlockerCreate,
    BlockerResolve,
)
from app.services.assembly_shipping.constants import (
    ASSEMBLY_STAGES,
    BLOCKER_TYPES,
    STAGE_PROGRESS,
    STAGE_REMAINING_DAYS,
    STAGE_TRANSITIONS,
)
from app.utils.number_generator import generate_sequential_no


class AssemblyCommissioningService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_tasks(
        self,
        *,
        project_id: Optional[int] = None,
        workshop_id: Optional[int] = None,
        machine_id: Optional[int] = None,
        stage: Optional[str] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[AssemblyCommissioningTask], int]:
        query = self.db.query(AssemblyCommissioningTask).filter(
            AssemblyCommissioningTask.tenant_id == self.tenant_id
        )
        if project_id:
            query = query.filter(AssemblyCommissioningTask.project_id == project_id)
        if workshop_id:
            query = query.filter(AssemblyCommissioningTask.workshop_id == workshop_id)
        if machine_id:
            query = query.filter(AssemblyCommissioningTask.machine_id == machine_id)
        if stage:
            query = query.filter(AssemblyCommissioningTask.stage == stage)
        if status:
            query = query.filter(AssemblyCommissioningTask.status == status)
        query = apply_keyword_filter(
            query,
            AssemblyCommissioningTask,
            keyword,
            ["task_no", "station_name", "owner_name", "remark"],
        )
        query = query.order_by(
            AssemblyCommissioningTask.status.asc(),
            AssemblyCommissioningTask.id.desc(),
        )
        total = query.count()
        rows = apply_pagination(query, offset, limit).all()
        return rows, total

    def get_task(self, task_id: int) -> AssemblyCommissioningTask:
        task = (
            self.db.query(AssemblyCommissioningTask)
            .filter(
                AssemblyCommissioningTask.id == task_id,
                AssemblyCommissioningTask.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not task:
            raise ValueError("装配联调任务不存在")
        return task

    def create_task(
        self, data: AssemblyTaskCreate, created_by: int
    ) -> AssemblyCommissioningTask:
        project = (
            self.db.query(Project)
            .filter(Project.id == data.project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")
        if data.machine_id:
            machine = (
                self.db.query(Machine)
                .filter(
                    Machine.id == data.machine_id,
                    Machine.project_id == data.project_id,
                    (Machine.tenant_id == self.tenant_id) | (Machine.tenant_id.is_(None)),
                )
                .first()
            )
            if not machine:
                raise ValueError("机台不存在或不属于该项目")

        task_no = generate_sequential_no(
            self.db,
            AssemblyCommissioningTask,
            "task_no",
            "ASM",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
            tenant_id=self.tenant_id,
        )
        task = AssemblyCommissioningTask(
            tenant_id=self.tenant_id,
            task_no=task_no,
            project_id=data.project_id,
            machine_id=data.machine_id,
            workshop_id=data.workshop_id,
            station_name=data.station_name,
            stage="KIT_READY",
            status="ACTIVE",
            progress_pct=STAGE_PROGRESS["KIT_READY"],
            owner_user_id=data.owner_user_id,
            owner_name=data.owner_name,
            planned_start=data.planned_start,
            planned_end=data.planned_end,
            predicted_fat_ready_date=self._predict_fat_ready("KIT_READY", data.planned_end),
            remark=data.remark,
            created_by=created_by,
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def update_task(
        self, task_id: int, data: AssemblyTaskUpdate
    ) -> AssemblyCommissioningTask:
        task = self.get_task(task_id)
        payload = data.model_dump(exclude_unset=True)
        for key, value in payload.items():
            setattr(task, key, value)
        if "progress_pct" not in payload:
            task.progress_pct = STAGE_PROGRESS.get(task.stage, task.progress_pct)
        task.predicted_fat_ready_date = self._predict_fat_ready(
            task.stage, task.planned_end
        )
        self.db.commit()
        self.db.refresh(task)
        return task

    def advance_stage(
        self, task_id: int, data: AssemblyAdvanceRequest
    ) -> AssemblyCommissioningTask:
        task = self.get_task(task_id)
        if task.status == "BLOCKED":
            raise ValueError("任务处于阻塞挂起状态，请先解除阻塞")
        if task.status == "CANCELLED":
            raise ValueError("任务已取消，无法推进")
        if task.stage not in ASSEMBLY_STAGES:
            raise ValueError(f"非法阶段: {task.stage}")

        allowed = STAGE_TRANSITIONS.get(task.stage, ())
        if data.target_stage:
            if data.target_stage not in ASSEMBLY_STAGES:
                raise ValueError(f"非法目标阶段: {data.target_stage}")
            if data.target_stage not in allowed:
                raise ValueError(
                    f"不允许从 {task.stage} 直接跳转到 {data.target_stage}"
                )
            next_stage = data.target_stage
        else:
            if not allowed:
                raise ValueError("已处于 FAT_READY，无法继续推进")
            next_stage = allowed[0]

        if task.actual_start is None:
            task.actual_start = date.today()
        task.stage = next_stage
        task.progress_pct = STAGE_PROGRESS[next_stage]
        task.predicted_fat_ready_date = self._predict_fat_ready(
            next_stage, task.planned_end
        )
        if data.remark:
            task.remark = data.remark
        if next_stage == "FAT_READY":
            task.status = "COMPLETED"
            task.actual_end = date.today()
            task.progress_pct = 100
        elif task.status == "COMPLETED":
            task.status = "ACTIVE"
        self.db.commit()
        self.db.refresh(task)
        return task

    def report_blocker(
        self, task_id: int, data: BlockerCreate, reported_by: int
    ) -> AssemblyBlocker:
        task = self.get_task(task_id)
        if data.blocker_type not in BLOCKER_TYPES:
            raise ValueError(f"非法阻塞类型: {data.blocker_type}")
        blocker = AssemblyBlocker(
            tenant_id=self.tenant_id,
            task_id=task.id,
            blocker_type=data.blocker_type,
            title=data.title,
            description=data.description,
            station_name=data.station_name or task.station_name,
            status="OPEN",
            linked_issue_id=data.linked_issue_id,
            linked_ref=data.linked_ref,
            reported_by=reported_by,
            reported_at=datetime.now(),
        )
        task.status = "BLOCKED"
        self.db.add(blocker)
        self.db.commit()
        self.db.refresh(blocker)
        return blocker

    def resolve_blocker(
        self, blocker_id: int, data: BlockerResolve, resolved_by: int
    ) -> AssemblyBlocker:
        blocker = (
            self.db.query(AssemblyBlocker)
            .filter(
                AssemblyBlocker.id == blocker_id,
                AssemblyBlocker.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not blocker:
            raise ValueError("阻塞记录不存在")
        if blocker.status != "OPEN":
            raise ValueError("阻塞已关闭")

        blocker.status = "RESOLVED"
        blocker.resolved_by = resolved_by
        blocker.resolved_at = datetime.now()
        blocker.resolution_note = data.resolution_note
        if data.linked_issue_id is not None:
            blocker.linked_issue_id = data.linked_issue_id
        if data.linked_ref is not None:
            blocker.linked_ref = data.linked_ref

        task = self.get_task(blocker.task_id)
        open_count = (
            self.db.query(AssemblyBlocker)
            .filter(
                AssemblyBlocker.task_id == task.id,
                AssemblyBlocker.tenant_id == self.tenant_id,
                AssemblyBlocker.status == "OPEN",
                AssemblyBlocker.id != blocker.id,
            )
            .count()
        )
        if open_count == 0 and task.status == "BLOCKED":
            task.status = "COMPLETED" if task.stage == "FAT_READY" else "ACTIVE"

        self.db.commit()
        self.db.refresh(blocker)
        return blocker

    def summary(
        self,
        *,
        project_id: Optional[int] = None,
        workshop_id: Optional[int] = None,
    ) -> dict:
        task_q = self.db.query(AssemblyCommissioningTask).filter(
            AssemblyCommissioningTask.tenant_id == self.tenant_id,
            AssemblyCommissioningTask.status.in_(("ACTIVE", "BLOCKED", "COMPLETED")),
        )
        if project_id:
            task_q = task_q.filter(AssemblyCommissioningTask.project_id == project_id)
        if workshop_id:
            task_q = task_q.filter(AssemblyCommissioningTask.workshop_id == workshop_id)
        tasks = task_q.all()
        total = len(tasks)
        completed = sum(1 for t in tasks if t.stage == "FAT_READY")
        blocked = sum(1 for t in tasks if t.status == "BLOCKED")
        in_progress = sum(1 for t in tasks if t.status == "ACTIVE")
        avg_progress = (
            round(sum(t.progress_pct for t in tasks) / total, 1) if total else 0.0
        )
        completion_rate = round(completed / total, 4) if total else 0.0

        station_q = (
            self.db.query(
                AssemblyBlocker.station_name,
                func.count(AssemblyBlocker.id).label("cnt"),
            )
            .filter(
                AssemblyBlocker.tenant_id == self.tenant_id,
                AssemblyBlocker.status == "OPEN",
            )
            .group_by(AssemblyBlocker.station_name)
            .order_by(func.count(AssemblyBlocker.id).desc())
        )
        if project_id or workshop_id:
            station_q = station_q.join(
                AssemblyCommissioningTask,
                AssemblyCommissioningTask.id == AssemblyBlocker.task_id,
            ).filter(AssemblyCommissioningTask.tenant_id == self.tenant_id)
            if project_id:
                station_q = station_q.filter(
                    AssemblyCommissioningTask.project_id == project_id
                )
            if workshop_id:
                station_q = station_q.filter(
                    AssemblyCommissioningTask.workshop_id == workshop_id
                )
        top_stations = [
            {"station_name": row.station_name or "未指定工位", "open_blockers": row.cnt}
            for row in station_q.limit(10).all()
        ]

        predicted_dates = [
            t.predicted_fat_ready_date
            for t in tasks
            if t.predicted_fat_ready_date and t.stage != "FAT_READY"
        ]
        return {
            "total_tasks": total,
            "in_progress_machines": in_progress,
            "blocked_count": blocked,
            "fat_ready_count": completed,
            "completion_rate": completion_rate,
            "avg_progress_pct": avg_progress,
            "top_blocked_stations": top_stations,
            "earliest_predicted_fat_ready": min(predicted_dates).isoformat()
            if predicted_dates
            else None,
            "latest_predicted_fat_ready": max(predicted_dates).isoformat()
            if predicted_dates
            else None,
        }

    @staticmethod
    def _predict_fat_ready(stage: str, planned_end: Optional[date]) -> date:
        remaining = STAGE_REMAINING_DAYS.get(stage, 10)
        base = planned_end or date.today()
        if stage == "FAT_READY":
            return base
        return base + timedelta(days=remaining) if planned_end else date.today() + timedelta(
            days=remaining
        )
