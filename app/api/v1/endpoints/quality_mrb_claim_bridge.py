# -*- coding: utf-8 -*-
"""质检隔离、MRB 评审与供应商索赔联动 API。"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.quality_mrb_claim_bridge import (
    QualityCostEntry,
    QualityDownstreamDoc,
    QualityIsolationLot,
    QualityMrbDecision,
    QualityNcr,
    SupplierQualityClaim,
)
from app.models.user import User
from app.schemas.quality_mrb_claim_bridge import (
    ClaimConfirmRequest,
    ClaimSettlementRequest,
    MrbDecisionRequest,
    SupplierClaimRequest,
    SyncFailInspectionRequest,
)
from app.services.quality_mrb_claim_bridge import (
    bridge_dashboard,
    create_supplier_claim,
    export_claims_csv,
    list_claims,
    list_cost_entries,
    list_isolation_queue,
    project_coq_stats,
    submit_mrb_decision,
    sync_fail_inspection_to_ncr,
)
from app.services.quality_mrb_claim_bridge.claim_service import (
    mark_settlement_deducted,
    update_vendor_confirm,
)
from app.services.quality_mrb_claim_bridge.gates import assert_batch_issuable
from app.services.quality_mrb_claim_bridge.tenant import has_table, require_tenant


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    require_tenant(user)
    response.headers["Cache-Control"] = "private, no-store"
    models = (
        QualityNcr,
        QualityIsolationLot,
        QualityMrbDecision,
        QualityDownstreamDoc,
        SupplierQualityClaim,
        QualityCostEntry,
    )
    if not all(has_table(db, m) for m in models):
        raise HTTPException(
            503,
            "质检MRB索赔联动表未安装，请执行 20261228_quality_mrb_claim_bridge 增量迁移",
        )


router = APIRouter(
    prefix="/quality-mrb-claim-bridge",
    tags=["质检隔离MRB索赔联动"],
    dependencies=[
        Depends(security.require_permission("quality:manage")),
        Depends(ready),
    ],
)

Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _call(db: Session, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("/dashboard")
def dashboard(db: Session = Database, user: User = Actor):
    return _call(db, bridge_dashboard, user)


@router.post("/ncr/from-fail-inspection")
def create_ncr_from_fail(
    body: SyncFailInspectionRequest,
    db: Session = Database,
    user: User = Actor,
):
    return _call(
        db,
        sync_fail_inspection_to_ncr,
        user,
        body.inspection_id,
        project_id=body.project_id,
        purchase_order_id=body.purchase_order_id,
        vendor_id=body.vendor_id,
        evidence_links=body.evidence_links,
        request_id=body.request_id,
    )


@router.get("/isolation-queue")
def isolation_queue(
    status: str = Query("ISOLATED"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    data = _call(
        db,
        list_isolation_queue,
        user,
        status=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(data["items"], data["total"])


@router.post("/mrb/decisions")
def mrb_decide(
    body: MrbDecisionRequest,
    db: Session = Database,
    user: User = Actor,
):
    return _call(
        db,
        submit_mrb_decision,
        user,
        body.ncr_id,
        body.disposition,
        quality_vote=body.quality_vote,
        engineering_vote=body.engineering_vote,
        purchasing_vote=body.purchasing_vote,
        production_vote=body.production_vote,
        risk_assessment=body.risk_assessment,
        approver_id=body.approver_id,
        approver_sign=body.approver_sign,
        remark=body.remark,
        rework_hours=body.rework_hours,
        material_cost=body.material_cost,
        labor_rate=body.labor_rate,
        scrap_amount=body.scrap_amount,
        request_id=body.request_id,
    )


@router.post("/claims")
def create_claim(
    body: SupplierClaimRequest,
    db: Session = Database,
    user: User = Actor,
):
    return _call(
        db,
        create_supplier_claim,
        user,
        body.ncr_id,
        body.claim_type,
        body.amount,
        evidence_links=body.evidence_links,
        remark=body.remark,
        request_id=body.request_id,
    )


@router.get("/claims")
def claims_list(
    vendor_id: int = Query(None),
    status: str = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    data = _call(
        db,
        list_claims,
        user,
        vendor_id=vendor_id,
        status=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(data["items"], data["total"])


@router.get("/claims/export.csv")
def claims_export(db: Session = Database, user: User = Actor):
    content = _call(db, export_claims_csv, user)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=supplier_quality_claims.csv"},
    )


@router.put("/claims/{claim_id}/vendor-confirm")
def claim_confirm(
    claim_id: int,
    body: ClaimConfirmRequest,
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, update_vendor_confirm, user, claim_id, body.status)


@router.put("/claims/{claim_id}/settlement")
def claim_settlement(
    claim_id: int,
    body: ClaimSettlementRequest,
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, mark_settlement_deducted, user, claim_id, body.deducted)


@router.get("/coq/stats")
def coq_stats(
    project_id: int = Query(None),
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, project_coq_stats, user, project_id)


@router.get("/coq/entries")
def coq_entries(
    project_id: int = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    data = _call(
        db,
        list_cost_entries,
        user,
        project_id=project_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(data["items"], data["total"])


@router.get("/gates/check-issue")
def check_issue_gate(
    batch_no: str = Query(None),
    material_id: int = Query(None),
    db: Session = Database,
    user: User = Actor,
):
    tid = require_tenant(user)
    assert_batch_issuable(db, tid, batch_no=batch_no, material_id=material_id)
    return {"ok": True, "batch_no": batch_no, "material_id": material_id}
