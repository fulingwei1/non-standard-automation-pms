# -*- coding: utf-8 -*-
"""
北交所 IPO 内控审计证据包 API（纯只读聚合）

- GET  /ipo-audit-pack/overview
- GET  /ipo-audit-pack/projects/{project_id}/healthcheck
- POST /ipo-audit-pack/healthcheck/batch
- GET  /ipo-audit-pack/projects/{project_id}/timeline
- GET  /ipo-audit-pack/projects/{project_id}/export
- POST /ipo-audit-pack/export/batch
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.core.auth import check_permission
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.ipo_audit_pack import IpoBatchExportRequest, IpoBatchHealthcheckRequest
from app.services.ipo_audit_pack.exporter import IpoAuditPackExporter
from app.services.ipo_audit_pack.service import IpoAuditPackService, parse_period

router = APIRouter(
    prefix="/ipo-audit-pack",
    tags=["ipo-audit-pack"],
    dependencies=[
        Depends(security.require_permission("ipo_audit:read")),
        Depends(deps.require_module("analytics")),
    ],
)


def _can_view_sensitive(user: User, db: Session) -> bool:
    """敏感字段查看：hr:read_sensitive 或 ipo_audit:export。"""
    return check_permission(user, "hr:read_sensitive", db) or check_permission(
        user, "ipo_audit:export", db
    )


def _service(db: Session, user: User) -> IpoAuditPackService:
    return IpoAuditPackService(db, can_view_sensitive=_can_view_sensitive(user, db))


@router.get("/overview", response_model=ResponseModel, summary="IPO 审计就绪度总览")
def get_overview(
    keyword: Optional[str] = Query(None, description="项目编码/名称/客户关键词"),
    period: Optional[str] = Query(None, description="会计期间 YYYY-MM"),
    risk_level: Optional[str] = Query(
        None, description="风险等级过滤：low/medium/high/critical"
    ),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """按项目列出 IPO 审计就绪度（红黄绿），支持期间与风险过滤。"""
    period_start, period_end = parse_period(period=period)
    data = _service(db, current_user).overview(
        keyword=keyword,
        period_start=period_start,
        period_end=period_end,
        pagination=pagination,
        risk_level=risk_level,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/projects/{project_id}/healthcheck",
    response_model=ResponseModel,
    summary="单项目 IPO 证据链完整性体检",
)
def get_project_healthcheck(
    project_id: int = Path(..., description="项目ID"),
    period: Optional[str] = Query(None, description="会计期间 YYYY-MM"),
    include_evidence: bool = Query(True, description="是否返回证据明细"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """扫描 8 大证据节点，输出完整度、缺口与就绪度评分。"""
    period_start, period_end = parse_period(period=period)
    data = _service(db, current_user).healthcheck_project(
        project_id,
        period_start=period_start,
        period_end=period_end,
        include_evidence=include_evidence,
    )
    return ResponseModel(
        code=200,
        message=f"就绪度 {data['readiness_score']}（{data['risk_level']}）",
        data=data,
    )


@router.post(
    "/healthcheck/batch",
    response_model=ResponseModel,
    summary="多项目 IPO 证据链批量体检",
)
def post_batch_healthcheck(
    body: IpoBatchHealthcheckRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """对选定项目或当前租户活跃项目执行批量体检。"""
    period_start, period_end = parse_period(period=body.period)
    data = _service(db, current_user).healthcheck_batch(
        project_ids=body.project_ids,
        period_start=period_start,
        period_end=period_end,
        include_evidence=body.include_evidence,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/projects/{project_id}/timeline",
    response_model=ResponseModel,
    summary="全链路追溯时间轴",
)
def get_project_timeline(
    project_id: int = Path(..., description="项目ID"),
    period: Optional[str] = Query(None, description="会计期间 YYYY-MM"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """按时间排序输出立项→合同→采购→领料/工时→发货→终验→开票回款→售后事件。"""
    period_start, period_end = parse_period(period=period)
    data = _service(db, current_user).timeline(
        project_id, period_start=period_start, period_end=period_end
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/projects/{project_id}/export",
    summary="单项目证据包 ZIP 导出",
    dependencies=[Depends(security.require_permission("ipo_audit:export"))],
)
def export_project_pack(
    project_id: int = Path(..., description="项目ID"),
    period: Optional[str] = Query(None, description="会计期间 YYYY-MM"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """一键下载单项目 IPO 审计证据 ZIP（含 manifest / audit_index / 明细 CSV）。"""
    period_start, period_end = parse_period(period=period)
    svc = _service(db, current_user)
    checks = svc.resolve_export_targets(
        project_id=project_id,
        period_start=period_start,
        period_end=period_end,
    )
    return IpoAuditPackExporter().streaming_response(
        checks,
        period_start=period_start.isoformat() if period_start else None,
        period_end=period_end.isoformat() if period_end else None,
    )


@router.post(
    "/export/batch",
    summary="按项目/会计期间批量导出证据包 ZIP",
    dependencies=[Depends(security.require_permission("ipo_audit:export"))],
)
def export_batch_pack(
    body: IpoBatchExportRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """按项目列表或会计期间批量生成 ZIP 证据包。"""
    period_start, period_end = parse_period(period=body.period)
    svc = _service(db, current_user)
    checks = svc.resolve_export_targets(
        project_ids=body.project_ids,
        period_start=period_start,
        period_end=period_end,
    )
    return IpoAuditPackExporter().streaming_response(
        checks,
        period_start=period_start.isoformat() if period_start else None,
        period_end=period_end.isoformat() if period_end else None,
    )
