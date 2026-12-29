# -*- coding: utf-8 -*-
"""外协机加进度 / IQC 质检 / 供应商绩效 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.outsourcing_iqc import (
    ConcessionApproveRequest,
    IqcDispositionCreate,
    IqcInspectionCreate,
    MachiningTrackCreate,
    PerfEvaluateRequest,
    StageAdvanceRequest,
)
from app.services.outsourcing_iqc import IqcService, PerformanceService, StageService
from app.services.outsourcing_iqc.constants import PERM_APPROVE, PERM_CREATE, PERM_READ

router = APIRouter(prefix="/outsourcing-iqc", tags=["外协机加进度与IQC绩效"])


# ---------- 机加进度 ----------


@router.get("/tracks")
def list_tracks(
    keyword: Optional[str] = Query(None),
    vendor_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    alert_level: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """机加进度追踪列表。"""
    svc = StageService(db)
    data = svc.list_tracks(
        current_user,
        pagination,
        keyword=keyword,
        vendor_id=vendor_id,
        project_id=project_id,
        alert_level=alert_level,
        status=status,
    )
    data["items"] = [svc.serialize(row) for row in data["items"]]
    return data


@router.post("/tracks")
def create_track(
    body: MachiningTrackCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """创建机加进度追踪。"""
    svc = StageService(db)
    track = svc.create_track(body, current_user)
    return svc.serialize(track)


@router.get("/tracks/{track_id}")
def get_track(
    track_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """机加进度详情（含工序节点）。"""
    svc = StageService(db)
    return svc.serialize(svc.get_track(track_id, current_user))


@router.post("/tracks/{track_id}/advance")
def advance_stage(
    track_id: int,
    body: StageAdvanceRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """顺序推进机加工序节点。"""
    svc = StageService(db)
    track = svc.advance_stage(
        track_id,
        current_user,
        target_stage=body.target_stage,
        completed_at=body.completed_at,
        delay_reason=body.delay_reason,
        remark=body.remark,
    )
    return svc.serialize(track)


@router.post("/tracks/refresh-alerts")
def refresh_alerts(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """批量刷新超期预警级别。"""
    return StageService(db).refresh_alerts(current_user)


@router.get("/alerts")
def list_alerts(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """黄/红超期预警列表。"""
    svc = StageService(db)
    return [svc.serialize(row) for row in svc.list_alerts(current_user)]


# ---------- IQC ----------


@router.get("/inspections")
def list_inspections(
    keyword: Optional[str] = Query(None),
    vendor_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    order_id: Optional[int] = Query(None),
    inspect_result: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """来料检验单列表。"""
    svc = IqcService(db)
    data = svc.list_inspections(
        current_user,
        pagination,
        keyword=keyword,
        vendor_id=vendor_id,
        project_id=project_id,
        order_id=order_id,
        inspect_result=inspect_result,
    )
    data["items"] = [svc.serialize_inspection(row) for row in data["items"]]
    return data


@router.post("/inspections")
def create_inspection(
    body: IqcInspectionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """登记来料检验。"""
    svc = IqcService(db)
    row = svc.create_inspection(body, current_user)
    return svc.serialize_inspection(row)


@router.get("/inspections/{inspection_id}")
def get_inspection(
    inspection_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """来料检验详情。"""
    svc = IqcService(db)
    return svc.serialize_inspection(svc.get_inspection(inspection_id, current_user))


@router.post("/inspections/{inspection_id}/dispositions")
def create_disposition(
    inspection_id: int,
    body: IqcDispositionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """不合格处置（让步/供应商返工/退货急补）。"""
    svc = IqcService(db)
    disp = svc.create_disposition(inspection_id, body, current_user)
    return svc.serialize_disposition(disp)


@router.post("/dispositions/{disposition_id}/approve-concession")
def approve_concession(
    disposition_id: int,
    body: ConcessionApproveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_APPROVE)),
):
    """让步接收工程技术审批放行。"""
    svc = IqcService(db)
    disp = svc.approve_concession(
        disposition_id,
        current_user,
        engineering_sign=body.engineering_sign,
        remark=body.remark,
    )
    return svc.serialize_disposition(disp)


# ---------- 绩效 ----------


@router.post("/performance/evaluate")
def evaluate_performance(
    body: PerfEvaluateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """按时间窗口聚合外协供应商 OTD/FPY/评级。"""
    return PerformanceService(db).evaluate_all(
        current_user,
        period_type=body.period_type,
        period_key=body.period_key,
        vendor_ids=body.vendor_ids,
    )


@router.get("/performance/leaderboard")
def performance_leaderboard(
    period_type: str = Query("MONTH"),
    period_key: str = Query(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """外协供应商绩效红黑榜。"""
    return PerformanceService(db).leaderboard(
        current_user, period_type=period_type, period_key=period_key
    )


@router.get("/dashboard")
def dashboard(
    period_type: str = Query("MONTH"),
    period_key: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """工作台概览：预警数 + 绩效榜。"""
    from datetime import date

    stage_svc = StageService(db)
    alerts = stage_svc.list_alerts(current_user)
    key = period_key or date.today().strftime("%Y-%m")
    board = PerformanceService(db).leaderboard(
        current_user, period_type=period_type, period_key=key
    )
    yellow = sum(1 for a in alerts if a.alert_level == "YELLOW")
    red = sum(1 for a in alerts if a.alert_level == "RED")
    return {
        "alert_yellow": yellow,
        "alert_red": red,
        "alerts": [stage_svc.serialize(a) for a in alerts[:20]],
        "leaderboard": board[:20],
        "period_type": period_type,
        "period_key": key,
    }
