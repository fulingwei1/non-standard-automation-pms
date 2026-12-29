# -*- coding: utf-8 -*-
"""
角色工作台聚合 API。

端点前缀：/role-workbench
"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.services.role_workbench import RoleWorkbenchService
from app.services.role_workbench.access import require_workbench_access

router = APIRouter(
    prefix="/role-workbench",
    tags=["角色工作台"],
    dependencies=[Depends(security.get_current_active_user)],
)


class FromTaskBody(BaseModel):
    """按任务报工请求体。"""

    task_id: int = Field(..., gt=0, description="任务ID")
    hours: float = Field(..., gt=0, description="工时小时数")
    work_date: Optional[date] = Field(None, description="工作日期 YYYY-MM-DD")
    work_content: Optional[str] = Field(None, description="工作内容")


def _service(db: Session, user: User) -> RoleWorkbenchService:
    return RoleWorkbenchService(db, user)


@router.get("/pm/projects", response_model=ResponseModel, summary="项目经理项目列表")
def list_pm_projects(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """返回当前租户在制项目。"""
    require_workbench_access(db, current_user, "pm")
    items = _service(db, current_user).list_pm_projects()
    return ResponseModel(
        code=200,
        message="项目经理项目列表",
        data={"items": items, "total": len(items)},
    )


@router.get(
    "/pm/projects/{project_id}/summary",
    response_model=ResponseModel,
    summary="项目经理单项目汇总",
)
def get_pm_summary(
    project_id: int = Path(..., gt=0, description="项目ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """聚合进度、齐套、风险、毛利与验收。"""
    require_workbench_access(db, current_user, "pm")
    data = _service(db, current_user).get_pm_summary(project_id)
    return ResponseModel(code=200, message="项目汇总", data=data)


@router.get("/engineer/inbox", response_model=ResponseModel, summary="工程师收件箱")
def get_engineer_inbox(
    limit: int = Query(20, ge=1, le=100, description="每类最多条数"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """驳回评审、待批 ECN 与呆滞复用建议。"""
    require_workbench_access(db, current_user, "engineer")
    data = _service(db, current_user).get_engineer_inbox(limit=limit)
    return ResponseModel(code=200, message="工程师收件箱", data=data)


@router.post(
    "/engineer/timesheet/copy-yesterday",
    response_model=ResponseModel,
    summary="复制昨日工时",
)
def copy_yesterday_timesheet(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """将昨日工时复制为今日草稿。"""
    require_workbench_access(db, current_user, "engineer")
    data = _service(db, current_user).copy_yesterday_timesheet()
    return ResponseModel(code=200, message="已复制昨日工时", data=data)


@router.post(
    "/engineer/timesheet/from-task",
    response_model=ResponseModel,
    summary="按任务报工",
)
def report_hours_from_task(
    body: FromTaskBody,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """根据任务生成 DRAFT 工时。"""
    require_workbench_access(db, current_user, "engineer")
    data = _service(db, current_user).report_hours_from_task(
        body.task_id,
        body.hours,
        work_date=body.work_date,
        work_content=body.work_content,
    )
    return ResponseModel(code=200, message="已生成工时草稿", data=data)


@router.get(
    "/executive/overview",
    response_model=ResponseModel,
    summary="管理层经营总览",
)
def get_executive_overview(
    limit: int = Query(20, ge=1, le=100, description="排行条数"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """异常项目、毛利排行与回款排行。"""
    require_workbench_access(db, current_user, "executive")
    data = _service(db, current_user).get_executive_overview(limit=limit)
    return ResponseModel(code=200, message="管理层经营总览", data=data)
