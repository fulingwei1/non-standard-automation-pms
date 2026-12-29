# -*- coding: utf-8 -*-
"""ITGC 运维审计台账 + 集团合并抵消 API（ZG-047/089/099~113/130~137）。"""

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.itgc_group_consolidation import (
    FinancialReportChecklist,
    FxBankReconciliation,
    GroupConsolidationElimination,
    InventoryGlReconciliation,
    ItgcBackupDrill,
    ItgcChangeRequest,
    ItgcControlAssessment,
    ItgcPrivilegedOp,
)
from app.models.user import User
from app.schemas.itgc_group_consolidation import (
    AuditPackExportResponse,
    FinancialReportChecklistResponse,
    FinancialReportChecklistSignRequest,
    FxBankReconciliationCreate,
    FxBankReconciliationResponse,
    GroupConsolidationEliminationCreate,
    GroupConsolidationEliminationResponse,
    InventoryGlReconciliationCreate,
    InventoryGlReconciliationResponse,
    ItgcBackupDrillCreate,
    ItgcBackupDrillResponse,
    ItgcChangeDeployRequest,
    ItgcChangeRequestCreate,
    ItgcChangeRequestResponse,
    ItgcControlAssessmentResponse,
    ItgcControlAssessmentUpsert,
    ItgcPrivilegedOpApproveRequest,
    ItgcPrivilegedOpCreate,
    ItgcPrivilegedOpResponse,
    ItgcPrivilegedOpReviewRequest,
)
from sqlalchemy import inspect

from app.services.itgc_group_consolidation import ItgcGroupConsolidationService

REQUIRED_MODELS = (
    ItgcChangeRequest,
    ItgcBackupDrill,
    ItgcPrivilegedOp,
    ItgcControlAssessment,
    InventoryGlReconciliation,
    FxBankReconciliation,
    GroupConsolidationElimination,
    FinancialReportChecklist,
)


def _has_table(db: Session, model) -> bool:
    return inspect(db.connection()).has_table(model.__tablename__)


def _ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    if not all(_has_table(db, m) for m in REQUIRED_MODELS):
        raise HTTPException(
            503,
            "ITGC/集团合并表未安装，请执行 20261229_itgc_group_consolidation 迁移",
        )


router = APIRouter(
    prefix="/itgc-group-consolidation",
    tags=["ITGC与集团合并抵消"],
    dependencies=[
        Depends(security.require_permission("finance:report:read")),
        Depends(_ready),
    ],
)
Database = Depends(deps.get_db)


def _svc(db: Session) -> ItgcGroupConsolidationService:
    return ItgcGroupConsolidationService(db)


# ---------- Change ----------
@router.post("/changes", response_model=ItgcChangeRequestResponse)
def create_change(
    body: ItgcChangeRequestCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_change(user.tenant_id, body, user)


@router.get("/changes")
def list_changes(
    keyword: str = Query("", max_length=50),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_changes(
        user.tenant_id, pagination, keyword=keyword, status=status
    )
    return pagination.to_response(
        [ItgcChangeRequestResponse.model_validate(i) for i in items], total
    )


@router.post("/changes/{change_id}/deploy", response_model=ItgcChangeRequestResponse)
def deploy_change(
    change_id: int,
    body: ItgcChangeDeployRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).deploy_change(user.tenant_id, change_id, body, user)


# ---------- Backup ----------
@router.post("/backup-drills", response_model=ItgcBackupDrillResponse)
def create_backup_drill(
    body: ItgcBackupDrillCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_backup_drill(user.tenant_id, body, user)


@router.get("/backup-drills")
def list_backup_drills(
    keyword: str = Query("", max_length=50),
    alert_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_backup_drills(
        user.tenant_id, pagination, keyword=keyword, alert_only=alert_only
    )
    return pagination.to_response(
        [ItgcBackupDrillResponse.model_validate(i) for i in items], total
    )


@router.post("/backup-drills/{drill_id}/record", response_model=ItgcBackupDrillResponse)
def record_backup_drill(
    drill_id: int,
    last_drill_at: date = Query(...),
    next_drill_due: Optional[date] = Query(None),
    rto_hours: Optional[Decimal] = Query(None),
    rpo_hours: Optional[Decimal] = Query(None),
    evidence_path: Optional[str] = Query(None),
    signer_id: Optional[int] = Query(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).record_backup_drill(
        user.tenant_id,
        drill_id,
        last_drill_at,
        next_drill_due,
        rto_hours,
        rpo_hours,
        evidence_path,
        signer_id,
    )


# ---------- Privileged ----------
@router.post("/privileged-ops", response_model=ItgcPrivilegedOpResponse)
def create_privileged_op(
    body: ItgcPrivilegedOpCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_privileged_op(user.tenant_id, body, user)


@router.get("/privileged-ops")
def list_privileged_ops(
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_privileged_ops(
        user.tenant_id, pagination, keyword=keyword
    )
    return pagination.to_response(
        [ItgcPrivilegedOpResponse.model_validate(i) for i in items], total
    )


@router.post(
    "/privileged-ops/{op_id}/approve", response_model=ItgcPrivilegedOpResponse
)
def approve_privileged_op(
    op_id: int,
    body: ItgcPrivilegedOpApproveRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).approve_privileged_op(user.tenant_id, op_id, body, user)


@router.post(
    "/privileged-ops/{op_id}/execute", response_model=ItgcPrivilegedOpResponse
)
def execute_privileged_op(
    op_id: int,
    after_snapshot: str = Query(..., min_length=1),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).execute_privileged_op(
        user.tenant_id, op_id, after_snapshot, user
    )


@router.post(
    "/privileged-ops/{op_id}/review", response_model=ItgcPrivilegedOpResponse
)
def review_privileged_op(
    op_id: int,
    body: ItgcPrivilegedOpReviewRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).review_privileged_op(user.tenant_id, op_id, body, user)


# ---------- Controls ----------
@router.put("/controls", response_model=ItgcControlAssessmentResponse)
def upsert_control(
    body: ItgcControlAssessmentUpsert,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).upsert_control_assessment(user.tenant_id, body, user)


@router.get("/controls")
def list_controls(
    period: str = Query(..., pattern=r"^\d{4}-Q[1-4]$|^\d{4}-\d{2}$"),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items = _svc(db).list_control_assessments(user.tenant_id, period)
    return {
        "period": period,
        "items": [ItgcControlAssessmentResponse.model_validate(i) for i in items],
    }


# ---------- Inventory GL ----------
@router.post("/inventory-recons", response_model=InventoryGlReconciliationResponse)
def create_inventory_recon(
    body: InventoryGlReconciliationCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_inventory_recon(user.tenant_id, body, user)


@router.get("/inventory-recons")
def list_inventory_recons(
    period: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_inventory_recons(
        user.tenant_id, pagination, period=period
    )
    return pagination.to_response(
        [InventoryGlReconciliationResponse.model_validate(i) for i in items], total
    )


# ---------- FX Bank ----------
@router.post("/fx-bank-recons", response_model=FxBankReconciliationResponse)
def create_fx_bank_recon(
    body: FxBankReconciliationCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_fx_bank_recon(user.tenant_id, body, user)


@router.get("/fx-bank-recons")
def list_fx_bank_recons(
    period: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_fx_bank_recons(
        user.tenant_id, pagination, period=period
    )
    return pagination.to_response(
        [FxBankReconciliationResponse.model_validate(i) for i in items], total
    )


# ---------- Eliminations ----------
@router.post("/eliminations", response_model=GroupConsolidationEliminationResponse)
def create_elimination(
    body: GroupConsolidationEliminationCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).create_elimination(user.tenant_id, body, user)


@router.get("/eliminations")
def list_eliminations(
    period: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items, total = _svc(db).list_eliminations(
        user.tenant_id, pagination, period=period
    )
    return pagination.to_response(
        [GroupConsolidationEliminationResponse.model_validate(i) for i in items],
        total,
    )


@router.post(
    "/eliminations/{elim_id}/post",
    response_model=GroupConsolidationEliminationResponse,
)
def post_elimination(
    elim_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).post_elimination(user.tenant_id, elim_id, user)


@router.post(
    "/eliminations/{elim_id}/lock",
    response_model=GroupConsolidationEliminationResponse,
)
def lock_elimination(
    elim_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).lock_elimination(user.tenant_id, elim_id, user)


# ---------- Checklist ----------
@router.get("/checklists/{period}")
def get_checklist(
    period: str,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    items = _svc(db).ensure_checklist(user.tenant_id, period)
    return {
        "period": period,
        "items": [FinancialReportChecklistResponse.model_validate(i) for i in items],
    }


@router.post(
    "/checklists/{item_id}/sign", response_model=FinancialReportChecklistResponse
)
def sign_checklist(
    item_id: int,
    body: FinancialReportChecklistSignRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    return _svc(db).sign_checklist(
        user.tenant_id,
        item_id,
        body.role,
        body.signer_id,
        evidence_path=body.evidence_path,
        remark=body.remark,
    )


# ---------- Export ----------
@router.get("/export/{period}")
def export_audit_pack(
    period: str,
    format: str = Query("json", pattern=r"^(json|csv)$"),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:report:read")),
):
    svc = _svc(db)
    if format == "csv":
        content = svc.export_csv(user.tenant_id, period)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="itgc_gc_{period}.csv"'
            },
        )
    pack = svc.build_audit_pack(user.tenant_id, period)
    return AuditPackExportResponse(
        format="json",
        generated_at=pack["generated_at"],
        sections={
            "itgc": pack["itgc"],
            "inventory_fx": pack["inventory_fx"],
            "group_finance": pack["group_finance"],
            "period": pack["period"],
        },
    )
