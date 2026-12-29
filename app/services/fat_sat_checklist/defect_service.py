# -*- coding: utf-8 -*-
"""FAT/SAT 缺陷闭环服务。"""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.fat_sat_checklist import FatSatChecklistResult, FatSatChecklistRun, FatSatDefect
from app.schemas.fat_sat_checklist import DefectClose, DefectUpdate
from app.services.fat_sat_checklist.run_service import FatSatRunService


class FatSatDefectService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_open_defects(
        self,
        *,
        run_id: Optional[int] = None,
        only_open: bool = True,
        offset: int = 0,
        limit: int = 20,
    ):
        query = self.db.query(FatSatDefect).filter(
            FatSatDefect.tenant_id == self.tenant_id
        )
        if run_id is not None:
            query = query.filter(FatSatDefect.run_id == run_id)
        if only_open:
            query = query.filter(FatSatDefect.status != "CLOSED")
        total = query.count()
        rows = apply_pagination(
            query.order_by(FatSatDefect.is_blocker.desc(), FatSatDefect.id.desc()),
            offset,
            limit,
        ).all()
        return rows, total

    def get_defect(self, defect_id: int) -> FatSatDefect:
        defect = (
            self.db.query(FatSatDefect)
            .filter(
                FatSatDefect.id == defect_id,
                FatSatDefect.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not defect:
            raise ValueError("缺陷单不存在")
        return defect

    def update_defect(self, defect_id: int, data: DefectUpdate) -> FatSatDefect:
        defect = self.get_defect(defect_id)
        if defect.status == "CLOSED":
            raise ValueError("已关闭的缺陷不可修改")
        payload = data.model_dump(exclude_unset=True)
        for key, value in payload.items():
            setattr(defect, key, value)
        self.db.commit()
        self.db.refresh(defect)
        return defect

    def close_defect(
        self, defect_id: int, data: DefectClose, rechecked_by: int
    ) -> FatSatDefect:
        defect = self.get_defect(defect_id)
        if defect.status == "CLOSED":
            raise ValueError("缺陷已关闭")

        result = (
            self.db.query(FatSatChecklistResult)
            .filter(
                FatSatChecklistResult.id == defect.result_id,
                FatSatChecklistResult.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not result:
            raise ValueError("关联点检结果不存在")

        run = (
            self.db.query(FatSatChecklistRun)
            .filter(
                FatSatChecklistRun.id == defect.run_id,
                FatSatChecklistRun.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not run:
            raise ValueError("关联执行单不存在")
        if run.status == "RELEASED":
            raise ValueError("已放行执行单的缺陷不可再变更")

        defect.status = "CLOSED"
        defect.closed_at = datetime.now()
        defect.recheck_conclusion = data.recheck_conclusion
        defect.rechecked_by = rechecked_by

        result.result_status = data.result_status
        result.remark = data.recheck_conclusion
        result.checked_by = rechecked_by
        result.checked_at = datetime.now()

        self.db.flush()
        self.db.expire(run, ["results", "defects", "status"])
        FatSatRunService(self.db, self.tenant_id)._refresh_run_status(run)
        self.db.commit()
        self.db.refresh(defect)
        return defect
