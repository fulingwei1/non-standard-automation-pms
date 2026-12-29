# -*- coding: utf-8 -*-
"""
关联方及关联交易管控 API（ZG-123~129、ZG-157）
"""

from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.related_party_control import (
    DisclosureSummaryItem,
    FundOccupationAlertResponse,
    IntercompanyFundLedgerCreate,
    IntercompanyFundLedgerResponse,
    IntercompanyFundSettle,
    RelatedPartyControlConfigResponse,
    RelatedPartyControlConfigUpdate,
    RelatedPartyCreate,
    RelatedPartyResponse,
    RelatedPartyReviewCreate,
    RelatedPartyReviewResponse,
    RelatedPartyTransactionApprove,
    RelatedPartyTransactionCreate,
    RelatedPartyTransactionResponse,
    RelatedPartyUpdate,
)
from app.services.related_party_control_service import RelatedPartyControlService

router = APIRouter(
    prefix="/related-party-control",
    tags=["related-party-control"],
)


def _svc(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> RelatedPartyControlService:
    tenant_id = getattr(current_user, "tenant_id", None)
    if tenant_id is None:
        # 超管无租户时仍需显式租户；测试环境常见租户已挂在用户上
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少 tenant_id，无法访问关联方管控模块",
        )
    return RelatedPartyControlService(db, tenant_id=tenant_id, actor_id=current_user.id)


# ---------- config ----------


@router.get("/config", response_model=RelatedPartyControlConfigResponse)
def get_config(
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    return svc.get_or_create_config()


@router.put("/config", response_model=RelatedPartyControlConfigResponse)
def update_config(
    body: RelatedPartyControlConfigUpdate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.update_config(body.model_dump(exclude_unset=True))


# ---------- related parties ----------


@router.get("/parties")
def list_parties(
    keyword: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_related_parties(
        keyword, status_filter, pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [RelatedPartyResponse.model_validate(i).model_dump() for i in items],
        total,
    )


@router.post(
    "/parties",
    response_model=RelatedPartyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_party(
    body: RelatedPartyCreate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.create_related_party(body.model_dump())


@router.get("/parties/{party_id}", response_model=RelatedPartyResponse)
def get_party(
    party_id: int,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    return svc.get_related_party(party_id)


@router.put("/parties/{party_id}", response_model=RelatedPartyResponse)
def update_party(
    party_id: int,
    body: RelatedPartyUpdate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.update_related_party(party_id, body.model_dump(exclude_unset=True))


@router.post(
    "/reviews",
    response_model=RelatedPartyReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_review(
    body: RelatedPartyReviewCreate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.create_review(body.model_dump())


@router.get("/reviews")
def list_reviews(
    related_party_id: Optional[int] = Query(None),
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_reviews(
        related_party_id, pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [RelatedPartyReviewResponse.model_validate(i).model_dump() for i in items],
        total,
    )


@router.get("/audit-logs")
def list_audit_logs(
    related_party_id: Optional[int] = Query(None),
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_audit_logs(
        related_party_id, pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            {
                "id": i.id,
                "tenant_id": i.tenant_id,
                "related_party_id": i.related_party_id,
                "actor_id": i.actor_id,
                "action": i.action,
                "before_snapshot": i.before_snapshot,
                "after_snapshot": i.after_snapshot,
                "note": i.note,
                "created_at": i.created_at.isoformat() if i.created_at else None,
            }
            for i in items
        ],
        total,
    )


# ---------- transactions ----------


@router.get("/transactions")
def list_transactions(
    keyword: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_transactions(
        keyword, status_filter, pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            RelatedPartyTransactionResponse.model_validate(i).model_dump()
            for i in items
        ],
        total,
    )


@router.post(
    "/transactions",
    response_model=RelatedPartyTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_transaction(
    body: RelatedPartyTransactionCreate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.create_transaction(body.model_dump())


@router.get(
    "/transactions/{txn_id}", response_model=RelatedPartyTransactionResponse
)
def get_transaction(
    txn_id: int,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    return svc.get_transaction(txn_id)


@router.post(
    "/transactions/{txn_id}/approve",
    response_model=RelatedPartyTransactionResponse,
)
def approve_transaction(
    txn_id: int,
    body: RelatedPartyTransactionApprove,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.approve_transaction(
        txn_id,
        approval_passed=body.approval_passed,
        recused_approvers=body.recused_approvers,
        note=body.note,
    )


@router.post(
    "/transactions/{txn_id}/settle",
    response_model=RelatedPartyTransactionResponse,
)
def settle_transaction(
    txn_id: int,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.settle_transaction(txn_id)


@router.get("/disclosure-summary")
def disclosure_summary(
    total_sales: Optional[Decimal] = Query(None),
    total_purchase: Optional[Decimal] = Query(None),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    items = svc.disclosure_summary(total_sales, total_purchase)
    return {
        "items": [DisclosureSummaryItem(**i).model_dump() for i in items],
    }


# ---------- fund ledgers ----------


@router.get("/fund-ledgers")
def list_fund_ledgers(
    keyword: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_fund_ledgers(
        keyword, status_filter, pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            IntercompanyFundLedgerResponse.model_validate(i).model_dump()
            for i in items
        ],
        total,
    )


@router.post(
    "/fund-ledgers",
    response_model=IntercompanyFundLedgerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_fund_ledger(
    body: IntercompanyFundLedgerCreate,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.create_fund_ledger(body.model_dump())


@router.post(
    "/fund-ledgers/{ledger_id}/settle",
    response_model=IntercompanyFundLedgerResponse,
)
def settle_fund_ledger(
    ledger_id: int,
    body: IntercompanyFundSettle,
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:write")),
):
    return svc.settle_fund_ledger(ledger_id, body.settle_amount, body.note)


@router.get("/fund-alerts")
def list_fund_alerts(
    pagination=Depends(get_pagination_query),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
) -> Dict[str, Any]:
    items, total = svc.list_alerts(pagination.offset, pagination.limit)
    return pagination.to_response(
        [FundOccupationAlertResponse.model_validate(i).model_dump() for i in items],
        total,
    )


# ---------- exports ----------


@router.get("/exports/related-parties")
def export_related_parties(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    content, filename = svc.export_related_parties(fmt)
    media = "text/csv" if fmt == "csv" else "application/json"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exports/fairness")
def export_fairness(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    content, filename = svc.export_fairness_table(fmt)
    media = "text/csv" if fmt == "csv" else "application/json"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exports/fund-ledgers")
def export_fund_ledgers(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    svc: RelatedPartyControlService = Depends(_svc),
    _: User = Depends(security.require_permission("related_party:read")),
):
    content, filename = svc.export_fund_ledgers(fmt)
    media = "text/csv" if fmt == "csv" else "application/json"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/health")
def health() -> PlainTextResponse:
    return PlainTextResponse("ok")
