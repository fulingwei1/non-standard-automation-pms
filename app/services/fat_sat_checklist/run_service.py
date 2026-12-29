# -*- coding: utf-8 -*-
"""FAT/SAT 点检执行单与实测录入服务。"""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.fat_sat_checklist import (
    FatSatChecklistResult,
    FatSatChecklistRun,
    FatSatChecklistTemplate,
    FatSatDefect,
)
from app.schemas.fat_sat_checklist import ResultUpdate, RunCreate
from app.services.fat_sat_checklist.constants import RESULT_STATUS
from app.utils.number_generator import generate_sequential_no


class FatSatRunService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_runs(
        self,
        *,
        project_id: Optional[int] = None,
        checklist_type: Optional[str] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ):
        query = self.db.query(FatSatChecklistRun).filter(
            FatSatChecklistRun.tenant_id == self.tenant_id
        )
        if project_id is not None:
            query = query.filter(FatSatChecklistRun.project_id == project_id)
        if checklist_type:
            query = query.filter(FatSatChecklistRun.checklist_type == checklist_type)
        if status:
            query = query.filter(FatSatChecklistRun.status == status)
        query = apply_keyword_filter(
            query, FatSatChecklistRun, keyword, ["run_no", "equipment_type"]
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(FatSatChecklistRun.id.desc()), offset, limit
        ).all()
        return rows, total

    def get_run(self, run_id: int) -> FatSatChecklistRun:
        run = (
            self.db.query(FatSatChecklistRun)
            .filter(
                FatSatChecklistRun.id == run_id,
                FatSatChecklistRun.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not run:
            raise ValueError("点检执行单不存在")
        return run

    def create_run(
        self, data: RunCreate, created_by: Optional[int] = None
    ) -> FatSatChecklistRun:
        template = (
            self.db.query(FatSatChecklistTemplate)
            .filter(
                FatSatChecklistTemplate.id == data.template_id,
                FatSatChecklistTemplate.tenant_id == self.tenant_id,
                FatSatChecklistTemplate.is_active.is_(True),
            )
            .first()
        )
        if not template:
            raise ValueError("可用点检模板不存在")
        if not template.items:
            raise ValueError("模板没有检查项，无法实例化")

        run_no = generate_sequential_no(
            self.db,
            FatSatChecklistRun,
            "run_no",
            f"FSC{template.checklist_type}",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
        )
        run = FatSatChecklistRun(
            tenant_id=self.tenant_id,
            run_no=run_no,
            project_id=data.project_id,
            machine_id=data.machine_id,
            template_id=template.id,
            checklist_type=template.checklist_type,
            equipment_type=template.equipment_type,
            status="DRAFT",
            planned_date=data.planned_date,
            created_by=created_by,
            remark=data.remark,
        )
        self.db.add(run)
        self.db.flush()

        for item in sorted(template.items, key=lambda x: (x.sort_order, x.id)):
            self.db.add(
                FatSatChecklistResult(
                    tenant_id=self.tenant_id,
                    run_id=run.id,
                    template_item_id=item.id,
                    item_code=item.item_code,
                    item_name=item.item_name,
                    item_group=item.item_group,
                    standard_value=item.standard_value,
                    unit=item.unit,
                    result_status="PENDING",
                    is_blocker=bool(item.is_blocker),
                    sort_order=item.sort_order or 0,
                )
            )
        self.db.commit()
        self.db.refresh(run)
        return run

    def start_run(self, run_id: int) -> FatSatChecklistRun:
        run = self.get_run(run_id)
        if run.status not in ("DRAFT", "IN_PROGRESS"):
            raise ValueError("仅草稿或进行中的执行单可开始点检")
        run.status = "IN_PROGRESS"
        if not run.started_at:
            run.started_at = datetime.now()
        self.db.commit()
        self.db.refresh(run)
        return run

    def update_result(
        self, result_id: int, data: ResultUpdate, checked_by: int
    ) -> FatSatChecklistResult:
        result = (
            self.db.query(FatSatChecklistResult)
            .filter(
                FatSatChecklistResult.id == result_id,
                FatSatChecklistResult.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not result:
            raise ValueError("点检结果项不存在")
        run = self.get_run(result.run_id)
        if run.status in ("RELEASED",):
            raise ValueError("已放行的执行单不可再修改结果")
        if data.result_status not in RESULT_STATUS or data.result_status == "PENDING":
            raise ValueError("判定必须是 PASS/FAIL/NA")

        if run.status == "DRAFT":
            run.status = "IN_PROGRESS"
            run.started_at = run.started_at or datetime.now()

        result.actual_value = data.actual_value
        result.result_status = data.result_status
        result.photo_urls = data.photo_urls
        result.remark = data.remark
        result.checked_by = checked_by
        result.checked_at = datetime.now()

        if data.result_status == "FAIL":
            self._ensure_defect(result, checked_by, data.assignee_id, data.due_date)
        self._refresh_run_status(run)
        self.db.commit()
        self.db.refresh(result)
        return result

    def export_checklist(self, run_id: int) -> dict:
        run = self.get_run(run_id)
        results = sorted(run.results or [], key=lambda x: (x.sort_order, x.id))
        defects = [
            {
                "defect_no": d.defect_no,
                "title": d.title,
                "status": d.status,
                "is_blocker": d.is_blocker,
                "assignee_id": d.assignee_id,
                "due_date": d.due_date.isoformat() if d.due_date else None,
            }
            for d in (run.defects or [])
        ]
        release = run.release
        return {
            "run_no": run.run_no,
            "project_id": run.project_id,
            "machine_id": run.machine_id,
            "checklist_type": run.checklist_type,
            "equipment_type": run.equipment_type,
            "status": run.status,
            "items": [
                {
                    "item_code": r.item_code,
                    "item_name": r.item_name,
                    "item_group": r.item_group,
                    "standard_value": r.standard_value,
                    "actual_value": r.actual_value,
                    "result_status": r.result_status,
                    "is_blocker": r.is_blocker,
                    "photo_urls": r.photo_urls,
                    "checked_by": r.checked_by,
                    "checked_at": r.checked_at.isoformat() if r.checked_at else None,
                }
                for r in results
            ],
            "defects": defects,
            "release": None
            if not release
            else {
                "release_no": release.release_no,
                "status": release.status,
                "internal_signed_at": (
                    release.internal_signed_at.isoformat()
                    if release.internal_signed_at
                    else None
                ),
                "customer_signer_name": release.customer_signer_name,
                "customer_signed_at": (
                    release.customer_signed_at.isoformat()
                    if release.customer_signed_at
                    else None
                ),
                "released_at": (
                    release.released_at.isoformat() if release.released_at else None
                ),
            },
        }

    def _ensure_defect(
        self,
        result: FatSatChecklistResult,
        created_by: int,
        assignee_id: Optional[int],
        due_date,
    ) -> FatSatDefect:
        existing = (
            self.db.query(FatSatDefect)
            .filter(FatSatDefect.result_id == result.id)
            .first()
        )
        if existing:
            if existing.status == "CLOSED":
                existing.status = "OPEN"
                existing.closed_at = None
                existing.recheck_conclusion = None
                existing.rechecked_by = None
            if assignee_id is not None:
                existing.assignee_id = assignee_id
            if due_date is not None:
                existing.due_date = due_date
            return existing

        defect_no = generate_sequential_no(
            self.db,
            FatSatDefect,
            "defect_no",
            "FSD",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
        )
        defect = FatSatDefect(
            tenant_id=self.tenant_id,
            defect_no=defect_no,
            run_id=result.run_id,
            result_id=result.id,
            title=f"{result.item_code} {result.item_name} 不通过",
            description=result.remark or result.actual_value,
            is_blocker=bool(result.is_blocker),
            status="OPEN",
            assignee_id=assignee_id,
            due_date=due_date,
            created_by=created_by,
        )
        self.db.add(defect)
        self.db.flush()
        return defect

    def _refresh_run_status(self, run: FatSatChecklistRun) -> None:
        self.db.flush()
        results = (
            self.db.query(FatSatChecklistResult)
            .filter(
                FatSatChecklistResult.run_id == run.id,
                FatSatChecklistResult.tenant_id == self.tenant_id,
            )
            .all()
        )
        if not results:
            return
        open_blockers = (
            self.db.query(FatSatDefect)
            .filter(
                FatSatDefect.run_id == run.id,
                FatSatDefect.tenant_id == self.tenant_id,
                FatSatDefect.is_blocker.is_(True),
                FatSatDefect.status.in_(("OPEN", "IN_PROGRESS")),
            )
            .count()
        )
        pending = any(r.result_status == "PENDING" for r in results)
        if open_blockers > 0:
            run.status = "BLOCKED"
            return
        if pending:
            run.status = "IN_PROGRESS"
            return
        run.status = "PENDING_RELEASE"
