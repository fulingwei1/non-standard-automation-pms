# -*- coding: utf-8 -*-
"""
发行人 IPO 四大循环迎检底稿包 + 跨项目成本异常 API

- GET  /finance/ipo-workpaper/dashboard
- GET  /finance/ipo-workpaper/anomalies
- POST /finance/ipo-workpaper/packages/generate
- POST /finance/ipo-workpaper/packages/export
- GET  /finance/ipo-workpaper/packages
- GET  /finance/ipo-workpaper/findings
- POST /finance/ipo-workpaper/findings/{id}/assign
- POST /finance/ipo-workpaper/findings/{id}/resolve
- POST /finance/ipo-workpaper/findings/{id}/close
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.ipo_workpaper import (
    IpoFindingAssignRequest,
    IpoFindingCloseRequest,
    IpoFindingResolveRequest,
    IpoWorkpaperGenerateRequest,
)
from app.services.ipo_workpaper_hub.service import IpoWorkpaperHubService

router = APIRouter(
    prefix="/finance/ipo-workpaper",
    tags=["ipo-workpaper-hub"],
)


def _svc(db: Session, user: User) -> IpoWorkpaperHubService:
    return IpoWorkpaperHubService(db, user)


@router.get(
    "/dashboard",
    response_model=ResponseModel,
    summary="四大循环合规健康度总览",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:read"))],
)
def get_dashboard(
    report_period: Optional[str] = Query(None, description="报告期"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).dashboard(report_period)
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/anomalies",
    response_model=ResponseModel,
    summary="跨项目成本串项异常扫描",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:read"))],
)
def get_anomalies(
    report_period: str = Query(..., description="报告期，如 2026-Q4"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).scan_anomalies(report_period)
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/packages/generate",
    response_model=ResponseModel,
    summary="一键生成 IPO 四大循环迎检底稿包",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:export"))],
)
def post_generate_package(
    body: IpoWorkpaperGenerateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    result = _svc(db, current_user).generate_package(
        body.report_period,
        persist_findings=body.persist_findings,
        remark=body.remark,
    )
    # 不把 zip_bytes 塞进 JSON
    payload = {
        "package": result["package"],
        "finding_ids": result["finding_ids"],
        "redlight_count": result["redlight_count"],
        "zip_size": len(result["zip_bytes"]),
    }
    return ResponseModel(code=200, message="底稿包已生成", data=payload)


@router.post(
    "/packages/export",
    summary="一键生成并下载 IPO 四大循环迎检底稿包 ZIP",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:export"))],
)
def post_export_package(
    body: IpoWorkpaperGenerateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    response, _meta = _svc(db, current_user).export_zip(
        body.report_period, remark=body.remark
    )
    return response


@router.get(
    "/packages",
    response_model=ResponseModel,
    summary="底稿包生成记录列表",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:read"))],
)
def list_packages(
    report_period: Optional[str] = Query(None, description="报告期过滤"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).list_packages(
        report_period=report_period, pagination=pagination
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/findings",
    response_model=ResponseModel,
    summary="发行人自查整改台账",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:read"))],
)
def list_findings(
    status_filter: Optional[str] = Query(None, alias="status", description="状态过滤"),
    cycle_key: Optional[str] = Query(None, description="循环过滤"),
    anomaly_type: Optional[str] = Query(None, description="异常类型过滤"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).list_findings(
        status_filter=status_filter,
        cycle_key=cycle_key,
        anomaly_type=anomaly_type,
        pagination=pagination,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/findings/{finding_id}/assign",
    response_model=ResponseModel,
    summary="指派整改责任人",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:write"))],
)
def assign_finding(
    body: IpoFindingAssignRequest,
    finding_id: int = Path(..., description="整改记录ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).assign_finding(
        finding_id, owner_id=body.owner_id, due_date=body.due_date
    )
    return ResponseModel(code=200, message="已指派", data=data)


@router.post(
    "/findings/{finding_id}/resolve",
    response_model=ResponseModel,
    summary="提交整改证据",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:write"))],
)
def resolve_finding(
    body: IpoFindingResolveRequest,
    finding_id: int = Path(..., description="整改记录ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).resolve_finding(
        finding_id,
        evidence_note=body.evidence_note,
        evidence_file_path=body.evidence_file_path,
    )
    return ResponseModel(code=200, message="已提交整改证据", data=data)


@router.post(
    "/findings/{finding_id}/close",
    response_model=ResponseModel,
    summary="复核闭环核销",
    dependencies=[Depends(security.require_permission("finance:ipo_workpaper:write"))],
)
def close_finding(
    body: IpoFindingCloseRequest,
    finding_id: int = Path(..., description="整改记录ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    data = _svc(db, current_user).close_finding(
        finding_id, review_note=body.review_note
    )
    return ResponseModel(code=200, message="已闭环", data=data)
