"""按来源同步工时。项目与财务共享同一笔归集明细，研发单独记载。"""

from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models.timesheet import Timesheet
from app.common.date_range import get_month_range_by_ym
from app.services.payroll_cost.accrual import project_time, research_time
from app.services.payroll_cost.locking import ensure_open


class TimesheetSyncService:
    def __init__(self, db: Session):
        self.db = db

    def _load(self, tid):
        ts = self.db.query(Timesheet).filter(Timesheet.id == tid).first()
        if not ts:
            return None, dict(success=False, message="工时记录不存在")
        if ts.status != "APPROVED":
            return None, dict(success=False, message="只能同步已审批的工时记录")
        return ts, None

    def _project(self, pid, start=None, end=None):
        result = project_time(self.db, pid, start_date=start, end_date=end)
        return dict(
            success=True,
            created_count=result["created_count"],
            updated_count=result["updated_count"],
            fallback_count=len(result["fallback_ids"]),
            locked_count=result["locked"],
            message="项目及财务共用一套工时原单，已关账月份不变",
        )

    def _create_financial_cost_from_timesheet(self, timesheet):
        result = self._project(
            timesheet.project_id, timesheet.work_date, timesheet.work_date
        )
        return dict(
            **result,
            created=bool(result["created_count"]),
            updated=bool(result["updated_count"]),
        )

    def _create_rd_cost_from_timesheet(self, timesheet):
        return research_time(self.db, timesheet)

    def sync_to_finance(
        self, timesheet_id=None, project_id=None, year=None, month=None
    ):
        if timesheet_id:
            ts, error = self._load(timesheet_id)
            if error:
                return error
            if not ts.project_id or ts.rd_project_id:
                return dict(success=False, message="没有独立关联项目或应在研发核算")
            return self._create_financial_cost_from_timesheet(ts)
        if not project_id or not year or not month:
            return dict(success=False, message="参数不完整")
        return self._project(project_id, *get_month_range_by_ym(year, month))

    def sync_to_project(self, timesheet_id=None, project_id=None):
        if timesheet_id:
            return self.sync_to_finance(timesheet_id=timesheet_id)
        if project_id:
            return self._project(project_id)
        return dict(success=False, message="参数不完整")

    def sync_to_rd(self, timesheet_id=None, rd_project_id=None, year=None, month=None):
        if timesheet_id:
            ts, error = self._load(timesheet_id)
            if error:
                return error
            if not ts.rd_project_id:
                return dict(success=False, message="未关联研发项目")
            return self._create_rd_cost_from_timesheet(ts)
        if not (rd_project_id and year and month):
            return dict(success=False, message="参数不完整")
        start, end = get_month_range_by_ym(year, month)
        rows = (
            self.db.query(Timesheet)
            .filter(
                Timesheet.rd_project_id == rd_project_id,
                Timesheet.status == "APPROVED",
                Timesheet.work_date.between(start, end),
            )
            .order_by(Timesheet.id)
            .all()
        )
        results = [self._create_rd_cost_from_timesheet(ts) for ts in rows]
        return dict(
            success=True,
            created_count=sum(int(r["created"]) for r in results),
            updated_count=sum(int(r["updated"]) for r in results),
            fallback_count=sum(int(r["fallback"]) for r in results),
            errors=[],
            message="已按研发工时原单核对",
        )

    def sync_to_hr(
        self, year: int, month: int, department_id: Optional[int] = None
    ) -> Dict[str, Any]:
        from app.services.timesheet.overtime_calculation_service import (
            OvertimeCalculationService,
        )

        data = OvertimeCalculationService(self.db).get_overtime_statistics(
            year, month, department_id
        )
        return dict(success=True, data=data)

    def sync_all_on_approval(self, timesheet_id):
        ts, error = self._load(timesheet_id)
        if error:
            return error
        ensure_open(self.db, ts.tenant_id, ts.work_date)
        if ts.rd_project_id:
            return self.sync_to_rd(timesheet_id=timesheet_id)
        if ts.project_id:
            return self.sync_to_finance(timesheet_id=timesheet_id)
        return dict(success=True, message="其他费用待人工月结核对")
