# -*- coding: utf-8 -*-
"""财务凭证 ↔ 外部证据勾稽 API：/api/v1/finance/voucher-evidence。"""

from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.voucher_evidence import (
    EvidenceCreate,
    EvidenceImportCsv,
    EvidenceImportJson,
    ExtractRequest,
    LinkEvidenceRequest,
    ReconcileRequest,
    ResolveMatchRequest,
)
from app.services.voucher_evidence import (
    dashboard_service,
    evidence_service,
    export_service,
    extract_service,
    match_engine,
    resolution_service,
)

router = APIRouter(
    prefix="/finance/voucher-evidence",
    tags=["凭证外部证据勾稽"],
)


def _reader(
    user: User = Depends(security.require_permission("finance:voucher_evidence:read")),
) -> User:
    return user


def _writer(
    user: User = Depends(security.require_permission("finance:voucher_evidence:write")),
) -> User:
    return user


def _verifier(
    user: User = Depends(
        security.require_permission("finance:voucher_evidence:verify")
    ),
) -> User:
    return user


@router.get("/dashboard")
def get_dashboard(
    period: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_reader),
):
    return dashboard_service.summary(db, user.tenant_id, period=period)


@router.get("/evidences")
def list_evidences(
    evidence_type: Optional[str] = Query(None),
    period: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_reader),
):
    return evidence_service.list_evidences(
        db,
        user.tenant_id,
        evidence_type=evidence_type,
        period=period,
        keyword=keyword,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.post("/evidences")
def create_evidence(
    payload: EvidenceCreate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    row = evidence_service.create_evidence(db, user, payload.model_dump())
    db.commit()
    db.refresh(row)
    return evidence_service.serialize_evidence(row)


@router.post("/evidences/import-json")
def import_evidences_json(
    payload: EvidenceImportJson,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return evidence_service.import_json(db, user, payload.records)


@router.post("/evidences/import-csv")
def import_evidences_csv(
    payload: EvidenceImportCsv,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return evidence_service.import_csv(db, user, payload.content)


@router.post("/evidences/extract")
def extract_evidences(
    payload: ExtractRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    return extract_service.extract_from_system(db, user, period=payload.period)


@router.post("/reconcile")
def run_reconcile(
    payload: ReconcileRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_writer),
):
    tol = (
        Decimal(str(payload.amount_tolerance))
        if payload.amount_tolerance is not None
        else None
    )
    return match_engine.run_reconcile(
        db, user, period=payload.period, amount_tolerance=tol
    )


@router.get("/matches")
def list_matches(
    period: Optional[str] = Query(None),
    red_flag: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_reader),
):
    return match_engine.list_matches(
        db,
        user.tenant_id,
        period=period,
        red_flag=red_flag,
        status=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.post("/matches/{match_id}/link-evidence")
def link_evidence(
    match_id: int,
    payload: LinkEvidenceRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_verifier),
):
    return match_engine.link_evidence(db, user, match_id, payload.evidence_id)


@router.post("/matches/{match_id}/resolve")
def resolve_match(
    match_id: int,
    payload: ResolveMatchRequest,
    db: Session = Depends(deps.get_db),
    user: User = Depends(_verifier),
):
    return resolution_service.resolve_match(
        db,
        user,
        match_id,
        action=payload.action,
        note=payload.note,
        evidence_id=payload.evidence_id,
    )


@router.get("/export")
def export_red_flags(
    format: str = Query("csv", pattern="^(csv|json)$"),
    period: Optional[str] = Query(None),
    red_flag: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(_reader),
):
    if format == "json":
        body = export_service.export_json(
            db, user.tenant_id, period=period, red_flag=red_flag
        )
        return Response(
            content=body,
            media_type="application/json",
            headers={
                "Content-Disposition": "attachment; filename=voucher_evidence_red_flags.json"
            },
        )
    body = export_service.export_csv(
        db, user.tenant_id, period=period, red_flag=red_flag
    )
    return Response(
        content=body,
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=voucher_evidence_red_flags.csv"
        },
    )
