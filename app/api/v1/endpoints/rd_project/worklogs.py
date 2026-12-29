# -*- coding: utf-8 -*-
"""
研发项目工作日志管理
"""
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.rd_project import RdProject
from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.timesheet import (
    TimesheetCreate,
    TimesheetListResponse,
    TimesheetResponse,
)
from app.utils.db_helpers import get_or_404, save_obj

router = APIRouter()

# ==================== 研发项目工作日志 ====================

# 共 2 个路由

# ==================== 研发项目工作日志 ====================


@router.get("/{project_id}/worklogs", response_model=ResponseModel)
def get_rd_project_worklogs(
    *,
    db: Session = Depends(deps.get_db),
    project_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    user_id: Optional[int] = Query(None, description="用户ID筛选"),
    start_date: Optional[date] = Query(None, description="开始日期"),
    end_date: Optional[date] = Query(None, description="结束日期"),
    worklog_status: Optional[str] = Query(None, alias="status", description="状态筛选"),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    获取研发项目工作日志列表
    """
    get_or_404(db, RdProject, project_id, "研发项目不存在")

    query = db.query(Timesheet).filter(Timesheet.rd_project_id == project_id,Timesheet.tenant_id==current_user.tenant_id)

    if user_id:
        query = query.filter(Timesheet.user_id == user_id)
    if start_date:
        query = query.filter(Timesheet.work_date >= start_date)
    if end_date:
        query = query.filter(Timesheet.work_date <= end_date)
    if worklog_status:
        query = query.filter(Timesheet.status == worklog_status)

    total = query.count()
    timesheets = apply_pagination(
        query.order_by(desc(Timesheet.work_date), desc(Timesheet.created_at)),
        pagination.offset,
        pagination.limit,
    ).all()

    items = []
    for ts in timesheets:
        items.append(
            TimesheetResponse(
                id=ts.id,
                user_id=ts.user_id,
                user_name=ts.user_name,
                project_id=ts.project_id,
                rd_project_id=ts.rd_project_id,
                project_name=ts.project_name,
                task_id=ts.task_id,
                task_name=ts.task_name,
                work_date=ts.work_date,
                work_hours=ts.hours or Decimal("0"),
                work_type=ts.overtime_type or "NORMAL",
                description=ts.work_content,
                is_billable=True,
                status=ts.status or "DRAFT",
                approved_by=ts.approver_id,
                approved_at=ts.approve_time,
                created_at=ts.created_at,
                updated_at=ts.updated_at,
            )
        )

    return ResponseModel(
        code=200,
        message="success",
        data=TimesheetListResponse(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
            pages=pagination.pages_for_total(total),
        ),
    )


@router.post(
    "/{project_id}/worklogs", response_model=ResponseModel, status_code=status.HTTP_201_CREATED
)
def create_rd_project_worklog(
    *,
    db: Session = Depends(deps.get_db),
    project_id: int,
    worklog_in: TimesheetCreate,
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    创建研发项目工作日志
    """
    project = get_or_404(db, RdProject, project_id, "研发项目不存在")

    if not current_user.tenant_id or project.tenant_id!=current_user.tenant_id:
        raise HTTPException(404,"研发项目不存在")
    if worklog_in.project_id or worklog_in.rd_project_id not in (None,project_id):
        raise HTTPException(422,"研发工时不能重复分配到生产项目")
    # IPO：考勤与研发工时交叉硬校验
    from app.services.rd_cost_isolation_service import RdCostIsolationService

    RdCostIsolationService(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
    ).assert_timesheet_attendance_allowed(
        user_id=current_user.id,
        work_date=worklog_in.work_date,
        hours=worklog_in.work_hours or Decimal("0"),
    )
    from app.services.timesheet_records import new_record
    timesheet=new_record(db,current_user,worklog_in.model_copy(update={"rd_project_id":project_id}))
    save_obj(db, timesheet)

    return ResponseModel(
        code=201,
        message="工作日志创建成功",
        data=TimesheetResponse(
            id=timesheet.id,
            user_id=timesheet.user_id,
            user_name=timesheet.user_name,
            project_id=timesheet.project_id,
            rd_project_id=timesheet.rd_project_id,
            project_name=timesheet.project_name,
            task_id=timesheet.task_id,
            task_name=timesheet.task_name,
            work_date=timesheet.work_date,
            work_hours=timesheet.hours or Decimal("0"),
            work_type=timesheet.overtime_type or "NORMAL",
            description=timesheet.work_content,
            is_billable=True,
            status=timesheet.status or "DRAFT",
            approved_by=timesheet.approver_id,
            approved_at=timesheet.approve_time,
            created_at=timesheet.created_at,
            updated_at=timesheet.updated_at,
        ),
    )
