# -*- coding: utf-8 -*-
"""IPO 收入确认合规 API：规则引擎 / 先备货治理 / 六单穿行 / 底稿导出。"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.revenue_compliance import RevenueRecognitionRule
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.revenue_compliance import (
    DashboardSummary,
    PreconditionCheckRequest,
    RecognitionCreate,
    RecognitionResponse,
    RuleResponse,
    RuleUpsert,
    StockingApprove,
    StockingCreate,
    StockingLinkContract,
    StockingResponse,
)
from app.services.revenue_compliance.dashboard import RevenueComplianceDashboard
from app.services.revenue_compliance.export_service import (
    RevenueComplianceExportService,
)
from app.services.revenue_compliance.helpers import require_tenant_id
from app.services.revenue_compliance.rule_engine import RevenueRuleEngine
from app.services.revenue_compliance.stocking_service import (
    PreContractStockingService,
)
from app.services.revenue_compliance.walkthrough_service import WalkthroughService

router = APIRouter(
    prefix="/finance/revenue-compliance",
    tags=["IPO收入确认合规"],
)

Database = Depends(deps.get_db)


def _rules(db: Session) -> RevenueRuleEngine:
    return RevenueRuleEngine(db)


def _stock(db: Session) -> PreContractStockingService:
    return PreContractStockingService(db)


def _walk(db: Session) -> WalkthroughService:
    return WalkthroughService(db)


# ---------- KPI ----------


@router.get("/dashboard", response_model=ResponseModel[DashboardSummary])
def dashboard(
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    data = RevenueComplianceDashboard(db).summary(user)
    return ResponseModel(data=DashboardSummary(**data))


# ---------- 规则 ----------


@router.get(
    "/rules",
    response_model=ResponseModel[PaginatedResponse[RuleResponse]],
)
def list_rules(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    recognition_mode: Optional[str] = Query(None),
    contract_id: Optional[int] = Query(None),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    result = _rules(db).list_rules(
        user,
        pagination,
        keyword=keyword,
        recognition_mode=recognition_mode,
        contract_id=contract_id,
    )
    items = [RuleResponse.model_validate(i) for i in result["items"]]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )


@router.post("/rules", response_model=ResponseModel[RuleResponse])
def upsert_rule(
    body: RuleUpsert,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:write")
    ),
) -> Any:
    row = _rules(db).upsert_rule(user, body.model_dump())
    return ResponseModel(data=RuleResponse.model_validate(row))


# ---------- 前置校验 / 确认 ----------


@router.post("/preconditions/check", response_model=ResponseModel)
def check_preconditions(
    body: PreconditionCheckRequest,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    tid = require_tenant_id(user)
    engine = _rules(db)
    rule = None
    if body.rule_id:
        rule = (
            db.query(RevenueRecognitionRule)
            .filter(
                RevenueRecognitionRule.tenant_id == tid,
                RevenueRecognitionRule.id == body.rule_id,
            )
            .first()
        )
    else:
        rule = engine.resolve_rule(tid, body.contract_id, body.project_id)
    passed, errors, detail = engine.check_preconditions(
        tid,
        body.contract_id,
        body.recognition_mode,
        project_id=body.project_id,
        milestone_name=body.milestone_name,
        progress_pct=body.progress_pct,
        rule=rule,
    )
    return ResponseModel(
        data={"passed": passed, "errors": errors, "detail": detail}
    )


@router.get(
    "/records",
    response_model=ResponseModel[PaginatedResponse[RecognitionResponse]],
)
def list_records(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None, alias="status"),
    contract_id: Optional[int] = Query(None),
    cutoff_only: bool = Query(False),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    result = _rules(db).list_records(
        user,
        pagination,
        keyword=keyword,
        status_filter=status,
        contract_id=contract_id,
        cutoff_only=cutoff_only,
    )
    items = [RecognitionResponse.model_validate(i) for i in result["items"]]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )


@router.post("/records", response_model=ResponseModel[RecognitionResponse])
def create_recognition(
    body: RecognitionCreate,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:write")
    ),
) -> Any:
    row = _rules(db).create_recognition(
        user,
        contract_id=body.contract_id,
        recognized_amount=body.recognized_amount,
        recognized_date=body.recognized_date,
        project_id=body.project_id,
        recognition_mode=body.recognition_mode,
        milestone_name=body.milestone_name,
        progress_pct=body.progress_pct,
        recognition_basis=body.recognition_basis,
        auto_confirm=body.auto_confirm,
    )
    return ResponseModel(data=RecognitionResponse.model_validate(row))


@router.post(
    "/records/{record_id}/confirm",
    response_model=ResponseModel[RecognitionResponse],
)
def confirm_recognition(
    record_id: int,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:approve")
    ),
) -> Any:
    row = _rules(db).confirm_record(user, record_id)
    return ResponseModel(data=RecognitionResponse.model_validate(row))


@router.get("/cutoff-scan", response_model=ResponseModel)
def cutoff_scan(
    project_id: Optional[int] = Query(None),
    as_of: Optional[date] = Query(None),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    tid = require_tenant_id(user)
    flags = _rules(db).scan_cutoff_risks(
        tid, as_of=as_of, project_id=project_id
    )
    return ResponseModel(data={"items": flags, "total": len(flags)})


# ---------- 先备货后签合同 ----------


@router.get(
    "/pre-contract-stocking",
    response_model=ResponseModel[PaginatedResponse[StockingResponse]],
)
def list_stocking(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    overdue_only: bool = Query(False),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    result = _stock(db).list_records(
        user,
        pagination,
        keyword=keyword,
        status_filter=status,
        overdue_only=overdue_only,
    )
    items = [StockingResponse.model_validate(i) for i in result["items"]]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )


@router.post(
    "/pre-contract-stocking",
    response_model=ResponseModel[StockingResponse],
)
def create_stocking(
    body: StockingCreate,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:write")
    ),
) -> Any:
    row = _stock(db).create_special_approval(
        user,
        special_reason=body.special_reason,
        estimated_amount=body.estimated_amount,
        approver_id=body.approver_id,
        expected_contract_date=body.expected_contract_date,
        first_action_date=body.first_action_date,
        project_id=body.project_id,
        opportunity_id=body.opportunity_id,
        trigger_type=body.trigger_type,
        trigger_ref=body.trigger_ref,
        remark=body.remark,
    )
    return ResponseModel(data=StockingResponse.model_validate(row))


@router.post(
    "/pre-contract-stocking/{stocking_id}/approve",
    response_model=ResponseModel[StockingResponse],
)
def approve_stocking(
    stocking_id: int,
    body: StockingApprove,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:approve")
    ),
) -> Any:
    row = _stock(db).approve(user, stocking_id, note=body.note)
    return ResponseModel(data=StockingResponse.model_validate(row))


@router.post(
    "/pre-contract-stocking/{stocking_id}/link-contract",
    response_model=ResponseModel[StockingResponse],
)
def link_stocking_contract(
    stocking_id: int,
    body: StockingLinkContract,
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:write")
    ),
) -> Any:
    row = _stock(db).link_contract(
        user,
        stocking_id,
        body.contract_id,
        actual_contract_date=body.actual_contract_date,
    )
    return ResponseModel(data=StockingResponse.model_validate(row))


@router.get("/pre-contract-stocking/scan", response_model=ResponseModel)
def scan_stocking_candidates(
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    items = _stock(db).scan_and_register_candidates(user)
    return ResponseModel(data={"items": items, "total": len(items)})


# ---------- 六单穿行 ----------


@router.get("/walkthrough", response_model=ResponseModel)
def walkthrough(
    contract_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    red_flags_only: bool = Query(False),
    as_of: Optional[date] = Query(None),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Any:
    """按合同/项目串联六单并执行真实性交叉核验。"""
    svc = _walk(db)
    if contract_id:
        data = svc.build_for_contract(user, contract_id, as_of=as_of)
        return ResponseModel(data=data)
    if project_id:
        data = svc.build_for_project(user, project_id, as_of=as_of)
        return ResponseModel(data=data)
    items = svc.list_walkthroughs(
        user,
        project_id=None,
        red_flags_only=red_flags_only,
        as_of=as_of,
        limit=50,
    )
    return ResponseModel(data={"items": items, "total": len(items)})


# ---------- 底稿导出 ----------


@router.get("/export")
def export_pack(
    fmt: str = Query("json", description="json/csv/markdown"),
    project_id: Optional[int] = Query(None),
    period_start: Optional[date] = Query(None),
    period_end: Optional[date] = Query(None),
    as_of: Optional[date] = Query(None),
    db: Session = Database,
    user: User = Depends(
        security.require_permission("finance:revenue_compliance:read")
    ),
) -> Response:
    content, media_type, filename = RevenueComplianceExportService(db).export(
        user,
        fmt=fmt,
        project_id=project_id,
        period_start=period_start,
        period_end=period_end,
        as_of=as_of,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
