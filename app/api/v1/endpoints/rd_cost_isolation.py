# -*- coding: utf-8 -*-
"""
北交所 IPO 研发成本硬隔离 API（ZG-088/145/146/160/161）
"""

from typing import Any, List, Optional

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.rd_cost_isolation import RdProjectClassification
from app.models.user import User
from app.schemas.rd_cost_isolation import (
    BoundaryRuleCreate,
    BoundaryRuleResponse,
    ComplianceDashboard,
    CostPostingAttempt,
    ExpenseReclassAction,
    ExpenseReclassCreate,
    ExpenseReclassResponse,
    InterceptLogResponse,
    InterceptResult,
    KeywordRuleCreate,
    KeywordRuleResponse,
    ProjectClassificationCreate,
    ProjectClassificationResponse,
    ProjectClassificationUpdate,
    SpinoffApprovalAction,
    SpinoffApprovalCreate,
    SpinoffApprovalResponse,
    TimesheetCleanRequest,
    TimesheetComplianceResponse,
    TimesheetScanRequest,
)
from app.services.rd_cost_isolation_service import RdCostIsolationService

router = APIRouter(
    prefix="/rd-cost-isolation",
    tags=["rd-cost-isolation"],
)


def _svc(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> RdCostIsolationService:
    return RdCostIsolationService(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
    )


# ---------- 边界规则 ----------
@router.post("/boundary-rules", response_model=BoundaryRuleResponse)
def create_boundary_rule(
    payload: BoundaryRuleCreate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.create_boundary_rule(payload)


@router.get("/boundary-rules", response_model=List[BoundaryRuleResponse])
def list_boundary_rules(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    return svc.list_boundary_rules()


# ---------- 项目分类 ----------
@router.post("/classifications", response_model=ProjectClassificationResponse)
def create_classification(
    payload: ProjectClassificationCreate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.create_classification(payload)


@router.patch(
    "/classifications/{classification_id}",
    response_model=ProjectClassificationResponse,
)
def update_classification(
    classification_id: int,
    payload: ProjectClassificationUpdate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.update_classification(classification_id, payload)


@router.get("/classifications")
def list_classifications(
    keyword: Optional[str] = Query(None, description="项目编码/名称"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    query = db.query(RdProjectClassification).filter(
        RdProjectClassification.tenant_id == current_user.tenant_id
    )
    query = apply_keyword_filter(
        query,
        RdProjectClassification,
        keyword,
        ["project_code", "project_name"],
    )
    total = query.count()
    rows = apply_pagination(
        query.order_by(RdProjectClassification.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    items = [ProjectClassificationResponse.model_validate(r) for r in rows]
    return pagination.to_response(items, total)


# ---------- 硬拦截 ----------
@router.post("/intercept/check", response_model=InterceptResult)
def check_intercept(
    payload: CostPostingAttempt,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.check_and_intercept(payload)


@router.get("/intercept/logs", response_model=List[InterceptLogResponse])
def list_intercept_logs(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    return svc.list_intercept_logs()


@router.patch("/intercept/logs/{log_id}")
def forbid_mutate_intercept_log(
    log_id: int,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    svc.update_intercept_log_forbidden(log_id)
    return {"success": False, "message": "拦截日志不可篡改"}


# ---------- 共性技术剥离 ----------
@router.post("/spinoff-approvals", response_model=SpinoffApprovalResponse)
def create_spinoff(
    payload: SpinoffApprovalCreate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.create_spinoff(payload)


@router.post(
    "/spinoff-approvals/{approval_id}/approve",
    response_model=SpinoffApprovalResponse,
)
def approve_spinoff(
    approval_id: int,
    payload: SpinoffApprovalAction,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.approve_spinoff(approval_id, payload.finance_review_notes)


@router.post(
    "/spinoff-approvals/{approval_id}/reject",
    response_model=SpinoffApprovalResponse,
)
def reject_spinoff(
    approval_id: int,
    payload: SpinoffApprovalAction,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.reject_spinoff(approval_id, payload.finance_review_notes)


@router.get("/spinoff-approvals", response_model=List[SpinoffApprovalResponse])
def list_spinoffs(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    return svc.list_spinoffs()


# ---------- 工时敏感词 ----------
@router.post("/keyword-rules", response_model=KeywordRuleResponse)
def create_keyword_rule(
    payload: KeywordRuleCreate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.create_keyword_rule(payload)


@router.get("/keyword-rules", response_model=List[KeywordRuleResponse])
def list_keyword_rules(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    return svc.list_keyword_rules()


@router.post("/timesheets/scan", response_model=List[TimesheetComplianceResponse])
def scan_timesheets(
    payload: TimesheetScanRequest,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.scan_timesheets(payload.items)


@router.post("/timesheets/clean", response_model=List[TimesheetComplianceResponse])
def clean_timesheets(
    payload: TimesheetCleanRequest,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.clean_timesheets(payload)


@router.get("/timesheets/checks", response_model=List[TimesheetComplianceResponse])
def list_timesheet_checks(
    status_filter: Optional[str] = Query(None, alias="status"),
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.list_timesheet_checks(status_filter)


# ---------- 差旅/报销重分类 ----------
@router.post("/expense-reclass", response_model=ExpenseReclassResponse)
def create_expense_reclass(
    payload: ExpenseReclassCreate,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.create_expense_reclass(payload)


@router.post(
    "/expense-reclass/{reclass_id}/process",
    response_model=ExpenseReclassResponse,
)
def process_expense_reclass(
    reclass_id: int,
    payload: ExpenseReclassAction,
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.process_expense_reclass(reclass_id, payload.action, payload.notes)


@router.get("/expense-reclass", response_model=List[ExpenseReclassResponse])
def list_expense_reclass(
    status_filter: Optional[str] = Query(None, alias="status"),
    svc: RdCostIsolationService = Depends(_svc),
) -> Any:
    return svc.list_expense_reclass(status_filter)


# ---------- 看板 / 导出 ----------
@router.get("/dashboard", response_model=ComplianceDashboard)
def get_dashboard(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    return svc.get_dashboard()


@router.get("/export/json")
def export_json(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    pack = svc.export_audit_pack()
    return JSONResponse(content=pack.model_dump(mode="json"))


@router.get("/export/csv")
def export_csv(svc: RdCostIsolationService = Depends(_svc)) -> Any:
    content = svc.export_audit_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=rd_cost_isolation_audit.csv"
        },
    )
