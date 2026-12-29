# -*- coding: utf-8 -*-
"""项目毛利润/净利润统一财务口径 API。"""

import csv
from io import StringIO
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.project import Project
from app.models.user import User
from app.schemas.project_profit_accounting import (
    AccrueProvisionRequest,
    AllocationCreate,
    AllocationSchemeUpdate,
    CommonPoolUpsert,
    PostAcceptanceExpenseCreate,
    ProvisionRateUpsert,
    ReverseProvisionRequest,
)
from app.services import project_profit_accounting as ppa


router = APIRouter(
    prefix="/project-profit-accounting",
    tags=["项目利润统一口径"],
)


def _require_tenant(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(403, "请选择有效公司")
    return int(user.tenant_id)


def _project(db: Session, user: User, project_id: int) -> Project:
    tenant_id = _require_tenant(user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(404, "项目不存在或不属于当前公司")
    return project


@router.get("/projects/{project_id}/profit")
def get_project_profit(
    project_id: int,
    allocation_scheme: Optional[str] = Query(
        None, description="STANDARD_SCIENTIFIC / SIMPLE_REVENUE"
    ),
    allocation_period: Optional[str] = Query(None, description="公共池所属期"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """单项目收入—COGS—毛利—终验后费用—期间费用—净利润瀑布。"""
    _project(db, current_user, project_id)
    result = ppa.calculate_project_profit(
        db,
        project_id,
        current_user.tenant_id,
        allocation_scheme=allocation_scheme,
        allocation_period=allocation_period,
    )
    if result.get("error"):
        raise HTTPException(404, result["error"])
    return result


@router.get("/company/summary")
def company_summary(
    limit: int = Query(100, ge=1, le=500),
    allocation_scheme: Optional[str] = Query(None),
    allocation_period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """全公司项目利润汇总。"""
    tenant_id = _require_tenant(current_user)
    del pagination  # 列表在服务内按 limit 截断；保留依赖以统一分页约定
    return ppa.batch_project_profits(
        db,
        tenant_id,
        limit=limit,
        allocation_scheme=allocation_scheme,
        allocation_period=allocation_period,
    )


@router.get("/projects/{project_id}/warranty-ledger")
def warranty_ledger(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    project = _project(db, current_user, project_id)
    return {
        "project_id": project.id,
        "balance": float(ppa.current_balance(db, project.id, project.tenant_id)),
        "entries": ppa.list_ledger(db, project.id, project.tenant_id),
    }


@router.post("/warranty-provision/accrue")
def accrue_provision(
    body: AccrueProvisionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    project = _project(db, current_user, body.project_id)
    try:
        result = ppa.accrue_on_final_acceptance(
            db,
            project,
            entry_date=body.entry_date,
            created_by=current_user.id,
            force=body.force,
        )
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.post("/warranty-provision/reverse")
def reverse_provision(
    body: ReverseProvisionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    project = _project(db, current_user, body.project_id)
    try:
        result = ppa.reverse_remaining(
            db,
            project,
            entry_date=body.entry_date,
            created_by=current_user.id,
            remark=body.remark,
        )
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("/warranty-provision/rate")
def get_rate(
    project_type: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    rate = ppa.get_provision_rate(db, tenant_id, project_type)
    return {"tenant_id": tenant_id, "project_type": project_type, "provision_rate": float(rate)}


@router.put("/warranty-provision/rate")
def put_rate(
    body: ProvisionRateUpsert,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    try:
        row = ppa.upsert_provision_rate(
            db,
            tenant_id=tenant_id,
            provision_rate=body.provision_rate,
            project_type=body.project_type,
            created_by=current_user.id,
            remark=body.remark,
        )
        db.commit()
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "project_type": row.project_type,
            "provision_rate": float(row.provision_rate),
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.post("/allocations")
def create_allocation(
    body: AllocationCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    project = _project(db, current_user, body.project_id)
    try:
        row = ppa.add_allocation(
            db,
            tenant_id=project.tenant_id,
            project_id=project.id,
            expense_class=body.expense_class,
            amount=body.amount,
            allocation_method=body.allocation_method,
            allocation_period=body.allocation_period,
            description=body.description,
            created_by=current_user.id,
        )
        db.commit()
        return {"id": row.id, "amount": float(row.amount), "expense_class": row.expense_class}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.post("/post-acceptance-expenses")
def create_post_acceptance_expense(
    body: PostAcceptanceExpenseCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    project = _project(db, current_user, body.project_id)
    try:
        row = ppa.record_post_acceptance_expense(
            db,
            project=project,
            expense_type=body.expense_type,
            amount=body.amount,
            expense_date=body.expense_date,
            expense_category=body.expense_category,
            tax_amount=body.tax_amount,
            description=body.description,
            created_by=current_user.id,
            apply_provision_offset=body.apply_provision_offset,
        )
        db.commit()
        return {
            "id": row.id,
            "amount": float(row.amount),
            "accounting_treatment": row.accounting_treatment,
            "provision_offset_amount": float(row.provision_offset_amount or 0),
            "excess_selling_amount": float(row.excess_selling_amount or 0),
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.post("/projects/{project_id}/snapshot")
def create_snapshot(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    _project(db, current_user, project_id)
    result = ppa.save_snapshot(
        db, project_id, current_user.tenant_id, created_by=current_user.id
    )
    if result.get("error"):
        raise HTTPException(404, result["error"])
    db.commit()
    return result


@router.get("/projects/{project_id}/ipo-export")
def ipo_export(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Response:
    """IPO 利润核对底稿 CSV 导出。"""
    _project(db, current_user, project_id)
    result = ppa.calculate_project_profit(db, project_id, current_user.tenant_id)
    if result.get("error"):
        raise HTTPException(404, result["error"])

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["项目利润核对底稿", result.get("project_code"), result.get("project_name")])
    writer.writerow(["收入口径", result.get("revenue_basis"), result.get("tax_rate")])
    writer.writerow(["终验截止日", result.get("final_acceptance_cutoff_date") or ""])
    writer.writerow([])
    writer.writerow(["瀑布项目", "方向", "金额"])
    for step in result.get("waterfall", []):
        writer.writerow([step["label"], step["sign"], step["amount"]])
    writer.writerow([])
    writer.writerow(["质保预计负债台账"])
    writer.writerow(["类型", "日期", "金额", "余额", "备注"])
    for entry in result.get("warranty_ledger", []):
        writer.writerow(
            [
                entry["entry_type"],
                entry["entry_date"] or "",
                entry["amount"],
                entry["balance_after"],
                entry.get("remark") or "",
            ]
        )
    content = buf.getvalue()
    filename = f"ipo-profit-{result.get('project_code') or project_id}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/allocation-scheme")
def get_allocation_scheme(
    fiscal_year: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    return ppa.get_scheme_setting(db, tenant_id, fiscal_year)


@router.put("/allocation-scheme")
def put_allocation_scheme(
    body: AllocationSchemeUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    try:
        result = ppa.set_default_scheme(
            db,
            tenant_id=tenant_id,
            new_scheme=body.default_scheme,
            changed_by=current_user.id,
            change_reason=body.change_reason,
            fiscal_year=body.fiscal_year,
            remark=body.remark,
        )
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("/allocation-scheme/audits")
def allocation_scheme_audits(
    fiscal_year: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    return {"items": ppa.list_scheme_audits(db, tenant_id, fiscal_year)}


@router.put("/common-pools")
def put_common_pool(
    body: CommonPoolUpsert,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    tenant_id = _require_tenant(current_user)
    try:
        row = ppa.upsert_common_pool(
            db,
            tenant_id=tenant_id,
            period=body.period,
            expense_class=body.expense_class,
            amount=body.amount,
            description=body.description,
            created_by=current_user.id,
        )
        db.commit()
        return {
            "id": row.id,
            "period": row.period,
            "expense_class": row.expense_class,
            "amount": float(row.amount),
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@router.get("/allocation-comparison")
def allocation_comparison(
    project_id: Optional[int] = Query(None),
    period: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """双口径并行试算与差异对照。"""
    tenant_id = _require_tenant(current_user)
    if project_id is not None:
        _project(db, current_user, project_id)
    try:
        return ppa.compare_allocation_schemes(
            db,
            tenant_id=tenant_id,
            project_id=project_id,
            period=period,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/allocation-comparison/export")
def allocation_comparison_export(
    project_id: Optional[int] = Query(None),
    period: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Response:
    """导出双口径分摊对比与差异说明 CSV 底稿。"""
    tenant_id = _require_tenant(current_user)
    if project_id is not None:
        _project(db, current_user, project_id)
    comparison = ppa.compare_allocation_schemes(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        period=period,
        limit=limit,
    )
    content = ppa.export_comparison_csv(comparison)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="allocation-comparison.csv"'
        },
    )
