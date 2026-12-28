# -*- coding: utf-8 -*-
"""月度财务关账 API：/api/v1/period-closing"""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.period_closing import AccountingPeriod
from app.models.user import User
from app.schemas.period_closing import (
    AccountingPeriodCreate,
    AccountingPeriodResponse,
    AdjustmentCreateRequest,
    AuditLogResponse,
    ChecklistItemResponse,
    ChecklistReportResponse,
    ClosePeriodRequest,
    GuardCheckRequest,
    GuardCheckResponse,
    PeriodListResponse,
    ReopenPeriodRequest,
    VoucherPreviewResponse,
)
from app.services.period_closing.closing import PeriodClosingService
from app.services.period_closing.guard import PeriodClosingGuardService, has_table
from app.services.period_closing.voucher import PeriodClosingVoucherService

router = APIRouter(
    prefix="/period-closing",
    tags=["period-closing"],
)

Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _ready(db: Session = Database):
    if not has_table(db, AccountingPeriod):
        raise HTTPException(
            503,
            "关账表未安装，请执行 20261228_period_closing 增量迁移",
        )


@router.get("/periods", response_model=PeriodListResponse)
def list_periods(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    items, total = PeriodClosingService(db).list_periods(user.tenant_id, pagination)
    return PeriodListResponse(
        items=[AccountingPeriodResponse.model_validate(i) for i in items],
        total=total,
    )


@router.post("/periods", response_model=AccountingPeriodResponse)
def create_period(
    body: AccountingPeriodCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:close")),
    _: None = Depends(_ready),
):
    row = PeriodClosingService(db).get_or_create(
        user.tenant_id, body.period, actor=user
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("/periods/{period}", response_model=AccountingPeriodResponse)
def get_period(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    return PeriodClosingService(db).get(user.tenant_id, period)


@router.post("/periods/{period}/checklist", response_model=ChecklistReportResponse)
def run_checklist(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:close")),
    _: None = Depends(_ready),
):
    row, report = PeriodClosingService(db).start_closing_check(
        user.tenant_id, period, user
    )
    return ChecklistReportResponse(
        period=report["period"],
        period_id=report["period_id"],
        blocker_count=report["blocker_count"],
        warning_count=report["warning_count"],
        can_close=report["can_close"],
        items=[ChecklistItemResponse.model_validate(i) for i in report["items"]],
    )


@router.get("/periods/{period}/checklist", response_model=ChecklistReportResponse)
def get_checklist(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    svc = PeriodClosingService(db)
    row = svc.get(user.tenant_id, period)
    from app.models.period_closing import PeriodClosingChecklistItem

    items = (
        db.query(PeriodClosingChecklistItem)
        .filter_by(tenant_id=user.tenant_id, period_id=row.id)
        .order_by(PeriodClosingChecklistItem.id)
        .all()
    )
    blockers = [i for i in items if i.severity == "BLOCKER" and i.status == "OPEN"]
    warnings = [i for i in items if i.severity == "WARNING" and i.status == "OPEN"]
    return ChecklistReportResponse(
        period=row.period,
        period_id=row.id,
        blocker_count=len(blockers),
        warning_count=len(warnings),
        can_close=len(blockers) == 0,
        items=[ChecklistItemResponse.model_validate(i) for i in items],
    )


@router.post("/periods/{period}/close", response_model=AccountingPeriodResponse)
def close_period(
    period: str,
    body: ClosePeriodRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:close")),
    _: None = Depends(_ready),
):
    return PeriodClosingService(db).close(
        user.tenant_id,
        period,
        user,
        force=body.force,
        force_note=body.force_note,
        request_id=body.request_id or str(uuid4()),
    )


@router.post("/periods/{period}/reopen", response_model=AccountingPeriodResponse)
def reopen_period(
    period: str,
    body: ReopenPeriodRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:reopen")),
    _: None = Depends(_ready),
):
    return PeriodClosingService(db).reopen(
        user.tenant_id,
        period,
        user,
        reason=body.reason,
        approver_id=body.approver_id,
        request_id=body.request_id or str(uuid4()),
    )


@router.post("/guard/check", response_model=GuardCheckResponse)
def guard_check(
    body: GuardCheckRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
):
    allowed, key, status, message = PeriodClosingGuardService(db).check(
        user.tenant_id, body.business_date, body.action
    )
    return GuardCheckResponse(
        allowed=allowed, period=key, status=status, message=message
    )


@router.post("/periods/{period}/vouchers/generate", response_model=VoucherPreviewResponse)
def generate_vouchers(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:close")),
    _: None = Depends(_ready),
):
    data = PeriodClosingVoucherService(db).generate(user.tenant_id, period, user)
    return VoucherPreviewResponse(**data)


@router.get("/periods/{period}/vouchers", response_model=VoucherPreviewResponse)
def preview_vouchers(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    data = PeriodClosingVoucherService(db).preview(user.tenant_id, period)
    return VoucherPreviewResponse(**data)


@router.get("/periods/{period}/vouchers/export")
def export_vouchers(
    period: str,
    format: str = Query("kingdee", pattern="^(kingdee|yonyou)$"),
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    content = PeriodClosingVoucherService(db).export_csv(
        user.tenant_id, period, fmt=format
    )
    filename = f"vouchers_{period}_{format}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/periods/{period}/audit-workbook")
def export_audit_workbook(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    content = PeriodClosingVoucherService(db).export_audit_workbook_csv(
        user.tenant_id, period
    )
    filename = f"ipo_cutoff_workbook_{period}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/adjustments")
def create_adjustment(
    body: AdjustmentCreateRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:close")),
    _: None = Depends(_ready),
):
    lines = [ln.model_dump() for ln in body.lines]
    entry = PeriodClosingVoucherService(db).create_adjustment(
        user.tenant_id,
        user,
        closed_period=body.closed_period,
        open_period=body.open_period,
        reason=body.reason,
        lines=lines,
        adjustment_type=body.adjustment_type,
    )
    return {"id": entry.id, "voucher_id": entry.voucher_id, "success": True}


@router.get("/periods/{period}/audit-logs")
def list_audit_logs(
    period: str,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("period_closing:read")),
    _: None = Depends(_ready),
):
    items, total = PeriodClosingService(db).list_audit_logs(
        user.tenant_id, period, pagination
    )
    return {
        "items": [AuditLogResponse.model_validate(i) for i in items],
        "total": total,
    }
