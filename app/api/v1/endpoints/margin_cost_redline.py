# -*- coding: utf-8 -*-
"""
项目毛利动态预警与成本红线看板 API（只读聚合 + 阈值/处置配置）。

端点前缀：/margin-cost-redline
"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.payroll_cost import csv_file
from app.core import security
from app.core.auth import check_permission
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.margin_cost_redline import (
    DispositionUpdateRequest,
    ThresholdUpdateRequest,
)
from app.services.margin_cost_redline import MarginCostRedlineService
from app.services.margin_cost_redline.service import COST_VIEW_PERMISSIONS

router = APIRouter(
    prefix="/margin-cost-redline",
    tags=["项目毛利成本红线看板"],
    dependencies=[Depends(security.get_current_active_user)],
)


def _service(db: Session, user: User) -> MarginCostRedlineService:
    return MarginCostRedlineService(db, user)


def _require_cost_view(db: Session, user: User) -> None:
    if not any(check_permission(user, code, db) for code in COST_VIEW_PERMISSIONS):
        raise HTTPException(403, "需要成本或财务报告查看权限")


@router.get("/dashboard", response_model=ResponseModel, summary="毛利成本红线看板")
def get_dashboard(
    risk_level: Optional[str] = Query(None, description="GREEN/YELLOW/RED"),
    pm_id: Optional[int] = Query(None, gt=0, description="项目经理ID"),
    department_id: Optional[int] = Query(None, gt=0, description="部门ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """全局 KPI + 项目红线排行（尊重成本金额可见权限）。"""
    data = _service(db, current_user).get_dashboard(
        risk_level=risk_level, pm_id=pm_id, department_id=department_id
    )
    return ResponseModel(code=200, message="毛利成本红线看板", data=data)


@router.get(
    "/projects/{project_id}",
    response_model=ResponseModel,
    summary="单项目成本结构下钻",
)
def get_project_drilldown(
    project_id: int = Path(..., gt=0, description="项目ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """预算 vs 实际 vs 预测拆解；无成本权限返回 403。"""
    _require_cost_view(db, current_user)
    data = _service(db, current_user).get_project_drilldown(project_id)
    return ResponseModel(code=200, message="项目成本红线下钻", data=data)


@router.get("/thresholds", response_model=ResponseModel, summary="获取红线阈值")
def get_thresholds(
    project_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _service(db, current_user).get_threshold(project_id)
    return ResponseModel(code=200, message="红线阈值", data=data)


@router.put("/thresholds", response_model=ResponseModel, summary="更新红线阈值")
def upsert_thresholds(
    body: ThresholdUpdateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    _require_cost_view(db, current_user)
    data = _service(db, current_user).upsert_threshold(body.model_dump(exclude_unset=True))
    return ResponseModel(code=200, message="红线阈值已更新", data=data)


@router.put(
    "/projects/{project_id}/disposition",
    response_model=ResponseModel,
    summary="更新预警处置状态",
)
def update_disposition(
    body: DispositionUpdateRequest,
    project_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    _require_cost_view(db, current_user)
    data = _service(db, current_user).update_disposition(
        project_id, body.status, body.management_note
    )
    return ResponseModel(code=200, message="处置状态已更新", data=data)


@router.get("/export/weekly-csv", summary="导出预警周报 CSV")
def export_weekly_csv(
    risk_level: Optional[str] = Query(None),
    pm_id: Optional[int] = Query(None, gt=0),
    department_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    _require_cost_view(db, current_user)
    rows = _service(db, current_user).export_weekly_csv_rows(
        risk_level=risk_level, pm_id=pm_id, department_id=department_id
    )
    filename = f"毛利成本红线预警周报_{date.today().isoformat()}"
    return csv_file(filename, rows)
