# -*- coding: utf-8 -*-
"""合同用印守卫 API：前缀 /api/v1/contract-seal-guard。"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.contract_seal_guard import (
    ArchiveUpdate,
    AuditEventOut,
    CheckRequest,
    CheckResult,
    ContractCaseCreate,
    ContractCaseOut,
    CountersignDecision,
    EvidenceOut,
    EvidenceSealRequest,
    HashVerifyRequest,
    HashVerifyResult,
    SealApplicationApprove,
    SealApplicationCreate,
    SealApplicationOut,
    SealAssetCreate,
    SealAssetOut,
    SealAssetUpdate,
    SealUsageCreate,
    SealUsageOut,
    WorkbenchOut,
)
from app.services.contract_seal_guard import ContractSealGuardService

router = APIRouter(
    prefix="/contract-seal-guard",
    tags=["contract-seal-guard"],
)


def _svc(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ContractSealGuardService:
    tenant_id = getattr(current_user, "tenant_id", None)
    if tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="缺少租户上下文")
    return ContractSealGuardService(db, int(tenant_id))


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


# ---------- 对外联动门禁 ----------
@router.post(
    "/check",
    response_model=CheckResult,
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def check_gate(
    body: CheckRequest,
    svc: ContractSealGuardService = Depends(_svc),
) -> CheckResult:
    """供后续模块联动调用的会签/用印/生效/哈希门禁。"""
    result = _call(svc.check, body.model_dump())
    return CheckResult(**result)


@router.get(
    "/workbench",
    response_model=WorkbenchOut,
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def workbench(svc: ContractSealGuardService = Depends(_svc)) -> WorkbenchOut:
    data = svc.workbench()
    return WorkbenchOut(
        pending_countersign=data["pending_countersign"],
        seal_applications=data["seal_applications"],
        overdue_dual_sign=data["overdue_dual_sign"],
        backdate_risks=data["backdate_risks"],
        seal_assets=data["seal_assets"],
    )


# ---------- 印章台账 ----------
@router.post(
    "/seals",
    response_model=SealAssetOut,
    dependencies=[Depends(security.require_permission("contract:sign"))],
)
def create_seal(
    body: SealAssetCreate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> SealAssetOut:
    return _call(svc.create_seal_asset, body.model_dump(), current_user)


@router.get(
    "/seals",
    response_model=List[SealAssetOut],
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def list_seals(
    active_only: bool = Query(True),
    svc: ContractSealGuardService = Depends(_svc),
) -> List[SealAssetOut]:
    return svc.list_seal_assets(active_only=active_only)


@router.patch(
    "/seals/{seal_id}",
    response_model=SealAssetOut,
    dependencies=[Depends(security.require_permission("contract:sign"))],
)
def update_seal(
    seal_id: int,
    body: SealAssetUpdate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> SealAssetOut:
    return _call(
        svc.update_seal_asset,
        seal_id,
        body.model_dump(exclude_unset=True),
        current_user,
    )


# ---------- 会签案件 ----------
@router.post(
    "/cases",
    response_model=ContractCaseOut,
    dependencies=[Depends(security.require_permission("contract:approve"))],
)
def create_case(
    body: ContractCaseCreate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> ContractCaseOut:
    return _call(svc.create_case, body.model_dump(), current_user)


@router.get(
    "/cases",
    response_model=List[ContractCaseOut],
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def list_cases(
    status: Optional[str] = Query(None),
    pending_countersign: bool = Query(False),
    overdue_only: bool = Query(False),
    backdate_only: bool = Query(False),
    svc: ContractSealGuardService = Depends(_svc),
) -> List[ContractCaseOut]:
    return svc.list_cases(
        status=status,
        pending_countersign=pending_countersign,
        overdue_only=overdue_only,
        backdate_only=backdate_only,
    )


@router.get(
    "/cases/{case_id}",
    response_model=ContractCaseOut,
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def get_case(case_id: int, svc: ContractSealGuardService = Depends(_svc)) -> ContractCaseOut:
    return _call(svc._get_case, case_id)


@router.post(
    "/nodes/{node_id}/decide",
    response_model=ContractCaseOut,
    dependencies=[Depends(security.require_permission("contract:approve"))],
)
def decide_node(
    node_id: int,
    body: CountersignDecision,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> ContractCaseOut:
    return _call(svc.decide_node, node_id, body.decision, body.comment, current_user)


@router.patch(
    "/cases/{case_id}/archive",
    response_model=ContractCaseOut,
    dependencies=[Depends(security.require_permission("contract:sign"))],
)
def update_archive(
    case_id: int,
    body: ArchiveUpdate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> ContractCaseOut:
    return _call(
        svc.update_archive,
        case_id,
        body.model_dump(exclude_unset=True),
        current_user,
    )


# ---------- 用印申请 / 登记 ----------
@router.post(
    "/applications",
    response_model=SealApplicationOut,
    dependencies=[Depends(security.require_permission("contract:approve"))],
)
def create_application(
    body: SealApplicationCreate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> SealApplicationOut:
    return _call(svc.create_seal_application, body.model_dump(), current_user)


@router.get(
    "/applications",
    response_model=List[SealApplicationOut],
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def list_applications(
    status: Optional[str] = Query(None),
    svc: ContractSealGuardService = Depends(_svc),
) -> List[SealApplicationOut]:
    return svc.list_seal_applications(status=status)


@router.post(
    "/applications/{application_id}/approve",
    response_model=SealApplicationOut,
    dependencies=[Depends(security.require_permission("contract:approve"))],
)
def approve_application(
    application_id: int,
    body: SealApplicationApprove,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> SealApplicationOut:
    return _call(
        svc.approve_seal_application,
        application_id,
        body.approved,
        body.reject_reason,
        current_user,
    )


@router.post(
    "/applications/{application_id}/register",
    response_model=SealUsageOut,
    dependencies=[Depends(security.require_permission("contract:sign"))],
)
def register_usage(
    application_id: int,
    body: SealUsageCreate,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> SealUsageOut:
    return _call(
        svc.register_seal_usage,
        application_id,
        body.model_dump(exclude_unset=True),
        current_user,
    )


# ---------- 存证 / 哈希校验 ----------
@router.post(
    "/evidence",
    response_model=EvidenceOut,
    dependencies=[Depends(security.require_permission("contract:sign"))],
)
def seal_evidence(
    body: EvidenceSealRequest,
    current_user: User = Depends(security.get_current_active_user),
    svc: ContractSealGuardService = Depends(_svc),
) -> EvidenceOut:
    return _call(svc.seal_evidence, body.model_dump(), current_user)


@router.post(
    "/hash-verify",
    response_model=HashVerifyResult,
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def hash_verify(
    body: HashVerifyRequest,
    svc: ContractSealGuardService = Depends(_svc),
) -> HashVerifyResult:
    result = _call(svc.verify_hash, body.model_dump(exclude_unset=True))
    return HashVerifyResult(**result)


@router.get(
    "/audit-events",
    response_model=List[AuditEventOut],
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def audit_events(
    case_id: Optional[int] = Query(None),
    svc: ContractSealGuardService = Depends(_svc),
) -> List[AuditEventOut]:
    return svc.list_audit_events(case_id=case_id)


@router.get(
    "/audit-export",
    dependencies=[Depends(security.require_permission("contract:read"))],
)
def audit_export(
    case_id: Optional[int] = Query(None),
    svc: ContractSealGuardService = Depends(_svc),
) -> Response:
    csv_text = svc.export_audit_csv(case_id=case_id)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="contract_seal_guard_audit.csv"'
        },
    )
