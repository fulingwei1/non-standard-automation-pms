# -*- coding: utf-8 -*-
"""
研发立项结题、知识产权与加计扣除辅助账 API。

前缀：/api/v1/rd-tax-ledger
独立命名空间，最小增量挂载。
"""

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.rd_tax_ledger import (
    RdTaxAuxiliaryLedgerPreview,
    RdTaxConfigResponse,
    RdTaxConfigUpdate,
    RdTaxCoreTechRatioView,
    RdTaxDashboardSummary,
    RdTaxExpenseCreate,
    RdTaxExpenseResponse,
    RdTaxIpAssetCreate,
    RdTaxIpAssetResponse,
    RdTaxIpAssetUpdate,
    RdTaxMilestoneCreate,
    RdTaxMilestoneResponse,
    RdTaxPersonnelHoursCreate,
    RdTaxPersonnelHoursResponse,
    RdTaxProjectApprove,
    RdTaxProjectClose,
    RdTaxProjectCreate,
    RdTaxProjectResponse,
    RdTaxProjectUpdate,
)
from app.services.rd_tax_ledger import (
    RdTaxConfigService,
    RdTaxExpenseService,
    RdTaxExportService,
    RdTaxIpService,
    RdTaxPersonnelService,
    RdTaxProjectService,
)
from app.services.rd_tax_ledger.constants import (
    PERM_APPROVE,
    PERM_EXPORT,
    PERM_READ,
    PERM_WRITE,
)

router = APIRouter(
    prefix="/rd-tax-ledger",
    tags=["rd-tax-ledger"],
)


def _tenant_id(user: User) -> int:
    return int(user.tenant_id or 0)


# ---------- Dashboard / Config ----------


@router.get("/dashboard", response_model=RdTaxDashboardSummary)
def get_dashboard(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    fiscal_year = year or date.today().year
    tenant_id = _tenant_id(current_user)
    project_svc = RdTaxProjectService(db)
    personnel_svc = RdTaxPersonnelService(db)
    ip_svc = RdTaxIpService(db)
    expense_svc = RdTaxExpenseService(db)
    counts = project_svc.dashboard_counts(tenant_id)
    ip_counts = ip_svc.counts(tenant_id)
    return RdTaxDashboardSummary(
        project_total=counts["project_total"],
        project_in_progress=counts["project_in_progress"],
        project_closed=counts["project_closed"],
        mix_warning_count=personnel_svc.warning_count(tenant_id, fiscal_year),
        full_time_count=personnel_svc.full_time_count(tenant_id, fiscal_year),
        ip_total=ip_counts["ip_total"],
        ip_granted=ip_counts["ip_granted"],
        expense_year_total=expense_svc.year_total(tenant_id, fiscal_year),
    )


@router.get("/config", response_model=RdTaxConfigResponse)
def get_config(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    return RdTaxConfigService(db).get_or_create(_tenant_id(current_user))


@router.put("/config", response_model=RdTaxConfigResponse)
def update_config(
    body: RdTaxConfigUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxConfigService(db).update(
        _tenant_id(current_user), body.model_dump(exclude_unset=True)
    )


# ---------- Projects ----------


@router.get("/projects", response_model=PaginatedResponse[RdTaxProjectResponse])
def list_projects(
    keyword: Optional[str] = Query(None),
    project_status: Optional[str] = Query(None, alias="status"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    items, total = RdTaxProjectService(db).list_projects(
        _tenant_id(current_user),
        keyword,
        project_status,
        pagination.offset,
        pagination.limit,
    )
    return PaginatedResponse(
        items=[RdTaxProjectResponse.model_validate(i) for i in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post("/projects", response_model=RdTaxProjectResponse, status_code=201)
def create_project(
    body: RdTaxProjectCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).create(
        _tenant_id(current_user), body.model_dump()
    )


@router.get("/projects/{project_id}", response_model=RdTaxProjectResponse)
def get_project(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    return RdTaxProjectService(db).get(_tenant_id(current_user), project_id)


@router.patch("/projects/{project_id}", response_model=RdTaxProjectResponse)
def update_project(
    project_id: int,
    body: RdTaxProjectUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).update(
        _tenant_id(current_user),
        project_id,
        body.model_dump(exclude_unset=True),
    )


@router.post("/projects/{project_id}/submit", response_model=RdTaxProjectResponse)
def submit_project(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).submit_approval(
        _tenant_id(current_user), project_id
    )


@router.post("/projects/{project_id}/approve", response_model=RdTaxProjectResponse)
def approve_project(
    project_id: int,
    body: RdTaxProjectApprove,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_APPROVE)),
):
    return RdTaxProjectService(db).approve(
        _tenant_id(current_user), project_id, body.approved, body.comment
    )


@router.post("/projects/{project_id}/start", response_model=RdTaxProjectResponse)
def start_project(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).start(_tenant_id(current_user), project_id)


@router.post("/projects/{project_id}/close", response_model=RdTaxProjectResponse)
def close_project(
    project_id: int,
    body: RdTaxProjectClose,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).close(
        _tenant_id(current_user),
        project_id,
        body.closure_result,
        body.closure_failure_reason,
        body.terminated,
    )


@router.get(
    "/projects/{project_id}/milestones",
    response_model=List[RdTaxMilestoneResponse],
)
def list_milestones(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    items = RdTaxProjectService(db).list_milestones(
        _tenant_id(current_user), project_id
    )
    return [RdTaxMilestoneResponse.model_validate(i) for i in items]


@router.post(
    "/projects/{project_id}/milestones",
    response_model=RdTaxMilestoneResponse,
    status_code=201,
)
def add_milestone(
    project_id: int,
    body: RdTaxMilestoneCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxProjectService(db).add_milestone(
        _tenant_id(current_user), project_id, body.model_dump()
    )


# ---------- Personnel ----------


@router.get(
    "/personnel-hours",
    response_model=PaginatedResponse[RdTaxPersonnelHoursResponse],
)
def list_personnel_hours(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    mix_warning_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    items, total = RdTaxPersonnelService(db).list_hours(
        _tenant_id(current_user),
        year,
        month,
        mix_warning_only,
        pagination.offset,
        pagination.limit,
    )
    return PaginatedResponse(
        items=[RdTaxPersonnelHoursResponse.model_validate(i) for i in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post(
    "/personnel-hours",
    response_model=RdTaxPersonnelHoursResponse,
    status_code=201,
)
def upsert_personnel_hours(
    body: RdTaxPersonnelHoursCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxPersonnelService(db).upsert(
        _tenant_id(current_user), body.model_dump()
    )


# ---------- IP ----------


@router.get("/ip-assets", response_model=PaginatedResponse[RdTaxIpAssetResponse])
def list_ip_assets(
    keyword: Optional[str] = Query(None),
    ip_type: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    items, total = RdTaxIpService(db).list_assets(
        _tenant_id(current_user),
        keyword,
        ip_type,
        pagination.offset,
        pagination.limit,
    )
    return PaginatedResponse(
        items=[RdTaxIpAssetResponse.model_validate(i) for i in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.get("/ip-assets/core-tech-ratio", response_model=RdTaxCoreTechRatioView)
def core_tech_ratio(
    fiscal_year: int = Query(..., ge=2000, le=2100),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    data = RdTaxIpService(db).core_tech_ratio_view(
        _tenant_id(current_user), fiscal_year
    )
    return RdTaxCoreTechRatioView(
        fiscal_year=data["fiscal_year"],
        total_core_tech_revenue=data["total_core_tech_revenue"],
        total_ip_count=data["total_ip_count"],
        core_tech_ip_count=data["core_tech_ip_count"],
        items=[RdTaxIpAssetResponse.model_validate(i) for i in data["items"]],
    )


@router.post("/ip-assets", response_model=RdTaxIpAssetResponse, status_code=201)
def create_ip_asset(
    body: RdTaxIpAssetCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxIpService(db).create(_tenant_id(current_user), body.model_dump())


@router.patch("/ip-assets/{ip_id}", response_model=RdTaxIpAssetResponse)
def update_ip_asset(
    ip_id: int,
    body: RdTaxIpAssetUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxIpService(db).update(
        _tenant_id(current_user), ip_id, body.model_dump(exclude_unset=True)
    )


# ---------- Expenses / Ledger ----------


@router.get("/expenses", response_model=PaginatedResponse[RdTaxExpenseResponse])
def list_expenses(
    fiscal_year: Optional[int] = Query(None, ge=2000, le=2100),
    project_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    items, total = RdTaxExpenseService(db).list_entries(
        _tenant_id(current_user),
        fiscal_year,
        project_id,
        pagination.offset,
        pagination.limit,
    )
    return PaginatedResponse(
        items=[RdTaxExpenseResponse.model_validate(i) for i in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post("/expenses", response_model=RdTaxExpenseResponse, status_code=201)
def create_expense(
    body: RdTaxExpenseCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    return RdTaxExpenseService(db).create(
        _tenant_id(current_user), body.model_dump()
    )


@router.get("/auxiliary-ledger/preview", response_model=RdTaxAuxiliaryLedgerPreview)
def preview_auxiliary_ledger(
    fiscal_year: int = Query(..., ge=2000, le=2100),
    project_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    data = RdTaxExpenseService(db).build_auxiliary_preview(
        _tenant_id(current_user), fiscal_year, project_id
    )
    return RdTaxAuxiliaryLedgerPreview(**data)


@router.get("/auxiliary-ledger/export")
def export_auxiliary_ledger(
    fiscal_year: int = Query(..., ge=2000, le=2100),
    project_id: Optional[int] = Query(None),
    format: str = Query("csv", pattern="^(csv|excel|xlsx)$"),
    report_type: str = Query("auxiliary", pattern="^(auxiliary|high_tech)$"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_EXPORT)),
):
    exporter = RdTaxExportService(db)
    tenant_id = _tenant_id(current_user)
    if format in ("excel", "xlsx"):
        return exporter.export_excel(tenant_id, fiscal_year, project_id, report_type)
    return exporter.export_csv(tenant_id, fiscal_year, project_id, report_type)
