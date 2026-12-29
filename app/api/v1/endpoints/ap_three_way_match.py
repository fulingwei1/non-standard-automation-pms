"""采购三单匹配 API：/api/v1/ap-three-way-match。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.ap_three_way_match import (
    ApExceptionDecision,
    ApExceptionRequestCreate,
    ApMatchConfigUpdate,
    ApMatchRunRequest,
    ApPaymentDecision,
    ApPaymentRequestCreate,
    ApVendorInvoiceCreate,
)
from app.services.ap_three_way_match import (
    config_service,
    dashboard_service,
    exception_service,
    export_service,
    invoice_service,
    match_engine,
    payable_service,
    payment_service,
)

router = APIRouter(
    prefix="/ap-three-way-match",
    tags=["采购三单匹配"],
)


def _actor(
    user: User = Depends(security.require_permission("ap_three_way_match:read")),
) -> User:
    return user


def _writer(
    user: User = Depends(security.require_permission("ap_three_way_match:write")),
) -> User:
    return user


def _approver(
    user: User = Depends(security.require_permission("ap_three_way_match:approve")),
) -> User:
    return user


@router.get("/dashboard")
def get_dashboard(
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    return dashboard_service.summary(db, user.tenant_id)


@router.get("/config")
def get_config(
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    return config_service.get_or_create_config(db, user.tenant_id)


@router.put("/config")
def put_config(
    payload: ApMatchConfigUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    row = config_service.update_config(
        db, user.tenant_id, payload.model_dump(exclude_unset=True)
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/invoices")
def create_invoice(
    payload: ApVendorInvoiceCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return invoice_service.create_invoice(db, user, payload)


@router.get("/invoices")
def list_invoices(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    items, total = invoice_service.list_invoices(
        db,
        user.tenant_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    return invoice_service.get_invoice(db, user.tenant_id, invoice_id)


@router.post("/matches/run")
def run_match(
    payload: ApMatchRunRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return match_engine.run_match(
        db, user, payload.invoice_id, payload.purchase_order_id
    )


@router.get("/matches")
def list_matches(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    items, total = match_engine.list_matches(
        db,
        user.tenant_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get("/matches/{match_id}")
def get_match(
    match_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    return match_engine.get_match(db, user.tenant_id, match_id)


@router.post("/matches/{match_id}/post-payable")
def post_payable(
    match_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return payable_service.post_matched_invoice(db, user, match_id)


@router.post("/exceptions")
def create_exception(
    payload: ApExceptionRequestCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return exception_service.request_exception(db, user, payload)


@router.get("/exceptions")
def list_exceptions(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    items, total = exception_service.list_exceptions(
        db,
        user.tenant_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.post("/exceptions/{exception_id}/decide")
def decide_exception(
    exception_id: int,
    payload: ApExceptionDecision,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_approver),
):
    return exception_service.decide_exception(
        db, user, exception_id, payload.approve, payload.approval_note
    )


@router.get("/payables")
def list_payables(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    items, total = payable_service.list_ledgers(
        db,
        user.tenant_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get("/aging")
def get_aging(
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    return payable_service.aging_report(db, user.tenant_id)


@router.post("/payments")
def create_payment(
    payload: ApPaymentRequestCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return payment_service.create_payment_request(db, user, payload)


@router.get("/payments")
def list_payments(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    items, total = payment_service.list_payments(
        db,
        user.tenant_id,
        status_filter=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.post("/payments/{payment_id}/submit")
def submit_payment(
    payment_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return payment_service.submit_payment(db, user, payment_id)


@router.post("/payments/{payment_id}/decide")
def decide_payment(
    payment_id: int,
    payload: ApPaymentDecision,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_approver),
):
    return payment_service.decide_payment(
        db, user, payment_id, payload.approve, payload.approval_note
    )


@router.post("/payments/{payment_id}/execute")
def execute_payment(
    payment_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return payment_service.execute_payment(db, user, payment_id)


@router.get("/audit-export")
def audit_export(
    format: str = Query("csv", pattern="^(csv|json)$"),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_actor),
):
    if format == "json":
        content = export_service.export_json(db, user.tenant_id)
        return Response(
            content=content.encode("utf-8"),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="ap_four_way_audit.json"',
                "Cache-Control": "no-store",
            },
        )
    csv_body = export_service.export_csv(db, user.tenant_id)
    return Response(
        content=csv_body.encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="ap_four_way_audit.csv"',
            "Cache-Control": "no-store",
        },
    )
