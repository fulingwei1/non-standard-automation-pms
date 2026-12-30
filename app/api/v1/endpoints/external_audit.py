# -*- coding: utf-8 -*-
"""外部审计只读授权管理 + 访客门户 API。"""

from __future__ import annotations

import csv
import io
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core.security import require_permission
from app.models.external_audit import ExternalAuditAccessLog, ExternalAuditGrant
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.external_audit import (
    ExternalAuditAccessLogResponse,
    ExternalAuditDashboard,
    ExternalAuditGrantCreate,
    ExternalAuditGrantExtend,
    ExternalAuditGrantIssueResponse,
    ExternalAuditGrantResponse,
    ExternalAuditGrantRevoke,
    ExternalAuditGrantUpdate,
    PortalSummaryResponse,
    ScopeSummaryResponse,
)
from app.services.external_audit.access_log import ExternalAuditAccessLogService
from app.services.external_audit.constants import AUDIT_SCOPES
from app.services.external_audit.grant_service import ExternalAuditGrantService
from app.services.external_audit.guard import ExternalAuditGuard
from app.services.external_audit.portal import ExternalAuditPortalService

router = APIRouter(prefix="/system/external-audit", tags=["external-audit"])


def _tenant_id(user: User) -> int:
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少租户上下文",
        )
    return int(tid)


def _grant_response(grant: ExternalAuditGrant) -> ExternalAuditGrantResponse:
    return ExternalAuditGrantResponse.model_validate(grant)


# ---------------------------------------------------------------------------
# 管理端
# ---------------------------------------------------------------------------


@router.get("/dashboard", response_model=ResponseModel[ExternalAuditDashboard])
def dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> Any:
    """顶部汇总：生效授权、近 7 天访问/导出、拦截、即将到期。"""
    data = ExternalAuditGrantService(db).dashboard_summary(_tenant_id(current_user))
    return ResponseModel(data=ExternalAuditDashboard(**data))


@router.get("/grants", response_model=PaginatedResponse[ExternalAuditGrantResponse])
def list_grants(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None, alias="grant_status"),
    intermediary_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> Any:
    items, total = ExternalAuditGrantService(db).list_grants(
        _tenant_id(current_user),
        offset=pagination.offset,
        limit=pagination.limit,
        keyword=keyword,
        status_filter=status,
        intermediary_type=intermediary_type,
    )
    pages = (total + pagination.limit - 1) // pagination.limit if pagination.limit else 0
    return PaginatedResponse(
        items=[_grant_response(g) for g in items],
        total=total,
        page=pagination.page,
        page_size=pagination.limit,
        pages=pages,
    )


@router.post(
    "/grants",
    response_model=ResponseModel[ExternalAuditGrantIssueResponse],
)
def issue_grant(
    body: ExternalAuditGrantCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:write")),
) -> Any:
    """签发外部只读授权；明文令牌仅返回一次。"""
    grant, raw = ExternalAuditGrantService(db).issue(
        tenant_id=_tenant_id(current_user),
        org_name=body.org_name,
        intermediary_type=body.intermediary_type,
        visitor_name=body.visitor_name,
        visitor_email=body.visitor_email,
        scopes=body.scopes,
        effective_at=body.effective_at,
        expires_at=body.expires_at,
        mask_level=body.mask_level,
        watermark_template=body.watermark_template,
        issued_by=current_user.id,
        remark=body.remark,
        days_valid=body.days_valid,
    )
    db.commit()
    db.refresh(grant)
    return ResponseModel(
        data=ExternalAuditGrantIssueResponse(
            grant=_grant_response(grant),
            raw_token=raw,
        ),
        message="授权已签发，请妥善保存令牌（仅显示一次）",
    )


@router.get("/grants/{grant_id}", response_model=ResponseModel[ExternalAuditGrantResponse])
def get_grant(
    grant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> Any:
    grant = ExternalAuditGrantService(db).get(grant_id, _tenant_id(current_user))
    return ResponseModel(data=_grant_response(grant))


@router.post(
    "/grants/{grant_id}/extend",
    response_model=ResponseModel[ExternalAuditGrantResponse],
)
def extend_grant(
    grant_id: int,
    body: ExternalAuditGrantExtend,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:write")),
) -> Any:
    grant = ExternalAuditGrantService(db).extend(
        grant_id,
        _tenant_id(current_user),
        expires_at=body.expires_at,
        extra_days=body.extra_days,
    )
    db.commit()
    db.refresh(grant)
    return ResponseModel(data=_grant_response(grant))


@router.post(
    "/grants/{grant_id}/revoke",
    response_model=ResponseModel[ExternalAuditGrantResponse],
)
def revoke_grant(
    grant_id: int,
    body: ExternalAuditGrantRevoke,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:revoke")),
) -> Any:
    grant = ExternalAuditGrantService(db).revoke(
        grant_id,
        _tenant_id(current_user),
        revoked_by=current_user.id,
        reason=body.reason,
    )
    db.commit()
    db.refresh(grant)
    return ResponseModel(data=_grant_response(grant), message="授权已吊销")


@router.patch(
    "/grants/{grant_id}",
    response_model=ResponseModel[ExternalAuditGrantResponse],
)
def update_grant(
    grant_id: int,
    body: ExternalAuditGrantUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:write")),
) -> Any:
    grant = ExternalAuditGrantService(db).update_scopes_and_mask(
        grant_id,
        _tenant_id(current_user),
        scopes=body.scopes,
        mask_level=body.mask_level,
        watermark_template=body.watermark_template,
    )
    db.commit()
    db.refresh(grant)
    return ResponseModel(data=_grant_response(grant))


@router.get(
    "/access-logs",
    response_model=PaginatedResponse[ExternalAuditAccessLogResponse],
)
def list_access_logs(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    org_name: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    blocked: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> Any:
    tenant_id = _tenant_id(current_user)
    query = db.query(ExternalAuditAccessLog).filter(
        ExternalAuditAccessLog.tenant_id == tenant_id
    )
    query = apply_keyword_filter(
        query,
        ExternalAuditAccessLog,
        keyword,
        ["grant_no", "org_name", "visitor_name", "target_path"],
    )
    if org_name:
        query = query.filter(ExternalAuditAccessLog.org_name == org_name)
    if action:
        query = query.filter(ExternalAuditAccessLog.action == action)
    if blocked is not None:
        query = query.filter(ExternalAuditAccessLog.blocked == blocked)
    total = query.count()
    items = (
        apply_pagination(
            query.order_by(ExternalAuditAccessLog.id.desc()),
            pagination.offset,
            pagination.limit,
        ).all()
    )
    pages = (total + pagination.limit - 1) // pagination.limit if pagination.limit else 0
    return PaginatedResponse(
        items=[ExternalAuditAccessLogResponse.model_validate(x) for x in items],
        total=total,
        page=pagination.page,
        page_size=pagination.limit,
        pages=pages,
    )


@router.get("/access-logs/export")
def export_access_logs(
    org_name: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    blocked: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> StreamingResponse:
    tenant_id = _tenant_id(current_user)
    query = db.query(ExternalAuditAccessLog).filter(
        ExternalAuditAccessLog.tenant_id == tenant_id
    )
    if org_name:
        query = query.filter(ExternalAuditAccessLog.org_name == org_name)
    if action:
        query = query.filter(ExternalAuditAccessLog.action == action)
    if blocked is not None:
        query = query.filter(ExternalAuditAccessLog.blocked == blocked)
    rows = query.order_by(ExternalAuditAccessLog.id.desc()).limit(5000).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "grant_no",
            "org_name",
            "visitor_name",
            "action",
            "target_module",
            "target_path",
            "blocked",
            "block_reason",
            "client_ip",
            "created_at",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.grant_no,
                r.org_name,
                r.visitor_name,
                r.action,
                r.target_module,
                r.target_path,
                r.blocked,
                r.block_reason,
                r.client_ip,
                r.created_at.isoformat() if r.created_at else "",
            ]
        )
    ExternalAuditAccessLogService(db).write(
        tenant_id=tenant_id,
        action="EXPORT",
        target_module="access_logs",
        target_path="/system/external-audit/access-logs/export",
        http_method="GET",
        blocked=False,
        detail={"count": len(rows)},
    )
    db.commit()
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=external_audit_access_logs.csv"
        },
    )


@router.get("/scopes", response_model=ResponseModel)
def list_scopes(
    current_user: User = Depends(require_permission("system:external_audit:read")),
) -> Any:
    from app.services.external_audit.constants import SCOPE_LABELS

    return ResponseModel(
        data=[{"code": s, "label": SCOPE_LABELS.get(s, s)} for s in AUDIT_SCOPES]
    )


# ---------------------------------------------------------------------------
# 访客门户（外部令牌）
# ---------------------------------------------------------------------------


def require_external_audit_grant(
    request: Request,
    db: Session = Depends(get_db),
) -> ExternalAuditGrant:
    """外部审计令牌守卫依赖（只读 portal）。"""
    guard = ExternalAuditGuard(db)
    grant = guard.enforce(request)
    if grant is None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少外部审计令牌",
        )
    request.state.external_audit_grant = grant
    return grant


@router.get("/portal/me", response_model=ResponseModel[PortalSummaryResponse])
def portal_me(
    request: Request,
    db: Session = Depends(get_db),
    grant: ExternalAuditGrant = Depends(require_external_audit_grant),
) -> Any:
    data = ExternalAuditPortalService(db).portal_summary(grant)
    db.commit()
    return ResponseModel(data=PortalSummaryResponse(**data))


@router.get("/portal/summary", response_model=ResponseModel[PortalSummaryResponse])
def portal_summary(
    request: Request,
    db: Session = Depends(get_db),
    grant: ExternalAuditGrant = Depends(require_external_audit_grant),
) -> Any:
    data = ExternalAuditPortalService(db).portal_summary(grant)
    db.commit()
    return ResponseModel(data=PortalSummaryResponse(**data))


@router.get(
    "/portal/scopes/{scope}",
    response_model=ResponseModel[ScopeSummaryResponse],
)
def portal_scope(
    scope: str,
    request: Request,
    db: Session = Depends(get_db),
    grant: ExternalAuditGrant = Depends(require_external_audit_grant),
) -> Any:
    ExternalAuditGuard(db).require_scope(grant, scope, request)
    data = ExternalAuditPortalService(db).scope_summary(grant, scope, request=request)
    db.commit()
    return ResponseModel(data=ScopeSummaryResponse(**data))


@router.get("/portal/export/{scope}")
def portal_export(
    scope: str,
    request: Request,
    fmt: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    grant: ExternalAuditGrant = Depends(require_external_audit_grant),
) -> StreamingResponse:
    ExternalAuditGuard(db).require_scope(grant, scope, request)
    content, media_type, filename = ExternalAuditPortalService(db).export_scope(
        grant, scope, fmt=fmt, request=request
    )
    db.commit()
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
