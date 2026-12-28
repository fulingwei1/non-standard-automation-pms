# -*- coding: utf-8 -*-
"""工时数据同步端点."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.common.date_range import get_month_range_by_ym
from app.core import security
from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.common import ResponseModel
from app.services.timesheet.timesheet_sync_service import TimesheetSyncService

router = APIRouter()

SYNC_TARGETS = {"all", "finance", "rd", "project", "hr"}


def _sorted_ids(values: List[Optional[int]]) -> List[int]:
    return sorted({int(value) for value in values if value})


def _empty_summary(year: int, month: int, sync_target: str) -> Dict[str, Any]:
    return {
        "year": year,
        "month": month,
        "sync_target": sync_target,
        "approved_timesheets": 0,
        "project_ids": [],
        "rd_project_ids": [],
        "results": {},
        "failed_count": 0,
        "errors": [],
    }


@router.post("/sync", response_model=ResponseModel)
def sync_timesheet(
    year: int = Query(..., ge=2000, le=2100, description="年份"),
    month: int = Query(..., ge=1, le=12, description="月份"),
    project_id: Optional[int] = Query(None, description="项目ID"),
    sync_target: str = Query("all", description="同步目标: all/finance/rd/project/hr"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("cost:manage")),
) -> Any:
    """同步已审批工时到财务、项目、研发或 HR 统计链路."""
    target = (sync_target or "all").lower()
    if target not in SYNC_TARGETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的同步目标: {sync_target}",
        )

    from app.services.payroll_cost.locking import ensure_open
    from sqlalchemy.exc import IntegrityError
    from app.core.auth import check_permission
    from app.models.project import Project
    from app.models.rd_project import RdProject

    if not current_user.tenant_id:
        raise HTTPException(403, "请选择本公司账号")
    if target in ("rd", "hr", "all") and not check_permission(
        current_user, "hr:read_sensitive", db
    ):
        raise HTTPException(403, "无薪酬明细同步权限")
    month_start, month_end = get_month_range_by_ym(year, month)
    ensure_open(db, current_user.tenant_id, month_start)
    filters = [
        Timesheet.tenant_id == current_user.tenant_id,
        Timesheet.status == "APPROVED",
        Timesheet.work_date >= month_start,
        Timesheet.work_date <= month_end,
    ]
    if project_id:
        filters.extend(
            [Timesheet.project_id == project_id, Timesheet.rd_project_id.is_(None)]
        )
        if target in ("rd", "hr"):
            raise HTTPException(422, "研发或HR同步按公司和月份执行")

    timesheets = db.query(Timesheet).filter(*filters).all()
    if not timesheets:
        data = _empty_summary(year, month, target)
        return ResponseModel(code=200, message="没有已审批工时需要同步", data=data)

    service = TimesheetSyncService(db)
    project_ids = _sorted_ids(
        [ts.project_id for ts in timesheets if not ts.rd_project_id]
    )
    rd_project_ids = _sorted_ids([ts.rd_project_id for ts in timesheets])
    for model, keys in ((Project, project_ids), (RdProject, rd_project_ids)):
        if keys and db.query(model).filter(
            model.id.in_(keys), model.tenant_id == current_user.tenant_id
        ).count() != len(keys):
            raise HTTPException(409, "工时项目已失效或归属错误")
    data = _empty_summary(year, month, target)
    data.update(
        approved_timesheets=len(timesheets),
        project_ids=project_ids,
        rd_project_ids=rd_project_ids,
    )
    data["fallback_count"] = 0
    results = data["results"]
    try:
        if target in ("all", "finance", "project"):
            results["project"] = []
            for pid in project_ids:
                r = service.sync_to_finance(project_id=pid, year=year, month=month)
                data["fallback_count"] += r["fallback_count"]
                results["project"].append({"scope": {"project_id": pid}, "result": r})
        if target in ("all", "rd"):
            results["rd"] = []
            for rid in rd_project_ids:
                r = service.sync_to_rd(rd_project_id=rid, year=year, month=month)
                data["fallback_count"] += r["fallback_count"]
                results["rd"].append({"scope": {"rd_project_id": rid}, "result": r})
        if target in ("all", "hr"):
            # 人员级加班金额只在薪资核算页复核，不随普通同步结果返回。
            from app.services.timesheet.overtime_calculation_service import (
                OvertimeCalculationService,
            )

            stats = OvertimeCalculationService(db).get_overtime_statistics(
                year, month, tenant_id=current_user.tenant_id
            )
            results["hr"] = [
                {
                    "result": {
                        "success": True,
                        "total_overtime_hours": stats["total_overtime_hours"],
                    }
                }
            ]
        db.commit()
    except (ValueError, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(
            409,
            "工时同步未完成，已回滚。"
            + (str(exc) if isinstance(exc, ValueError) else "原始来源冲突"),
        ) from exc
    except Exception:
        db.rollback()
        raise
    return ResponseModel(
        code=200, message="已同步工时试算，正式分配以人工月结为准", data=data
    )
