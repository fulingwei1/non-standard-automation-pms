"""成本中心。表头合计、排序及下载始终使用相同的过滤条件。"""

from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.core.auth import check_permission
from app.core import security
from app.services.cost.controls import visible, select_costs, safe_cost_fields
from app.services.payroll_cost.approval import capabilities
from app.api.v1.endpoints.payroll_cost import csv_file

router = APIRouter(
    prefix="/cost-ledger",
    tags=["成本核算"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("cost-finance")),
    ],
)
D = Depends(deps.get_db)
U = Depends(security.get_current_active_user)


def authorize(db, user):
    if not any(
        check_permission(user, p, db) for p in ("cost:read", "cost:accounting:read")
    ):
        raise HTTPException(403, "需要成本查看权限")


def filtered(
    db: Session = D,
    user: User = U,
    project_id: int | None = Query(None, gt=0),
    range: str = "month",
    basis: str = "actual",
    cost_type: str = Query("", max_length=50),
    keyword: str = Query("", max_length=80),
):
    authorize(db, user)
    projects = visible(db, user)
    if project_id:
        projects = projects.filter(Project.id == project_id)
        if not projects.first():
            raise HTTPException(404, "项目不存在或超出可见范围")
    q = (
        db.query(ProjectCost, Project.project_name)
        .join(Project, Project.id == ProjectCost.project_id)
        .filter(
            ProjectCost.tenant_id == user.tenant_id,
            Project.id.in_(projects.with_entities(Project.id)),
        )
    )
    if basis not in ("plan", "actual"):
        raise HTTPException(422, "请分别查看计划或实际")
    q = select_costs(q, range, basis)
    if cost_type:
        categories = {
            "LABOR": ["LABOR", "人工", "人工成本", "人工费", "工资"],
            "MATERIAL": ["MATERIAL", "材料", "材料成本"],
            "OUTSOURCING": ["OUTSOURCING", "外包成本", "外协费用"],
        }
        q = q.filter(
            func.upper(ProjectCost.cost_type).in_(
                categories.get(cost_type.upper(), [cost_type.upper()])
            )
        )
    if keyword.strip():
        from app.common.query_filters import build_keyword_conditions
        from sqlalchemy import or_

        q = q.filter(
            or_(
                *build_keyword_conditions(
                    ProjectCost, keyword, ["source_no", "description", "cost_category"]
                ),
                *build_keyword_conditions(
                    Project, keyword, ["project_name", "project_code"]
                ),
            )
        )
    return q


@router.get("/projects")
def lookup(
    db: Session = D,
    user: User = U,
    keyword: str = Query("", max_length=80),
    pagination: PaginationParams = Depends(get_pagination_query),
):
    authorize(db, user)
    q = apply_keyword_filter(
        visible(db, user), Project, keyword, ["project_name", "project_code"]
    )
    total = q.count()
    rows = apply_pagination(
        q.order_by(Project.id.desc()), pagination.offset, pagination.limit
    ).all()
    return pagination.to_response(
        [dict(id=p.id, name=p.project_name, code=p.project_code) for p in rows], total
    )


def public_item(cost, name):
    result = dict(
        id=cost.id,
        project_id=cost.project_id,
        project_name=name,
        machine_id=cost.machine_id,
        cost_type=cost.cost_type,
        cost_category=cost.cost_category,
        cost_basis=cost.cost_basis or "ACTUAL",
        description=cost.description,
        amount=str(cost.amount),
        tax_amount=str(cost.tax_amount or 0),
        cost_date=cost.cost_date,
        source_no=cost.source_no,
        source_type=cost.source_type,
        created_by=cost.created_by,
    )
    return {**result, **safe_cost_fields(cost)}


@router.get("")
def ledger(
    q=Depends(filtered),
    db: Session = D,
    user: User = U,
    pagination: PaginationParams = Depends(get_pagination_query),
):
    total = q.count()
    by_type = {}
    for k, value in q.with_entities(
        ProjectCost.cost_type, func.sum(ProjectCost.amount)
    ).group_by(ProjectCost.cost_type):
        key = (k or "OTHER").upper()
        key = {
            "人工": "LABOR",
            "人工成本": "LABOR",
            "人工费": "LABOR",
            "材料成本": "MATERIAL",
            "材料": "MATERIAL",
            "外包成本": "OUTSOURCING",
        }.get(key, key)
        by_type[key] = str(Decimal(by_type.get(key, "0")) + value)
    amount = sum((Decimal(v) for v in by_type.values()), Decimal(0))
    rank = (
        q.with_entities(
            ProjectCost.project_id,
            Project.project_name,
            func.sum(ProjectCost.amount).label("total"),
        )
        .group_by(ProjectCost.project_id, Project.project_name)
        .order_by(func.sum(ProjectCost.amount).desc(), ProjectCost.project_id)
        .limit(10)
    )
    rows = apply_pagination(
        q.order_by(ProjectCost.cost_date.desc(), ProjectCost.id.desc()),
        pagination.offset,
        pagination.limit,
    )
    return dict(
        items=[public_item(c, name) for c, name in rows],
        total=total,
        page=pagination.page,
        pages=pagination.pages_for_total(total),
        page_size=pagination.page_size,
        summary=dict(
            total=str(amount),
            by_type=by_type,
            count=total,
            ranking=[dict(id=i, name=n, total=str(v)) for i, n, v in rank],
        ),
        rights=dict(
            create=check_permission(user, "cost:create", db),
            payroll=capabilities(db, user)["read"],
            allocate=check_permission(user, "cost:manage", db),
        ),
    )


@router.get("/export")
def export_costs(q=Depends(filtered)):
    if q.count() > 50000:
        raise HTTPException(422, "超出五万行，请按项目或期间分批导出")
    rows = [
        [
            "记录号",
            "项目编号",
            "项目名称",
            "机台ID",
            "发生日",
            "口径",
            "类型",
            "分类",
            "金额",
            "税额",
            "原单号",
            "说明",
        ]
    ]
    total = Decimal(0)
    for cost, name in q.order_by(ProjectCost.cost_date.desc(), ProjectCost.id.desc()):
        safe = public_item(cost, name)
        rows.append(
            [
                cost.id,
                cost.project_id,
                name,
                cost.machine_id,
                cost.cost_date,
                cost.cost_basis or "ACTUAL",
                cost.cost_type,
                cost.cost_category,
                cost.amount,
                cost.tax_amount,
                safe["source_no"],
                safe["description"],
            ]
        )
        total += cost.amount
    rows.append(["合计", "", "", "", "", "", "", "", total])
    return csv_file("project-costs-" + str(date.today()), rows)


@router.get("/projects/{project_id}/report")
def report(project_id: int, db: Session = D, user: User = U):
    from fastapi import Response
    from app.services.cost.cost_dashboard_service import CostDashboardService

    authorize(db, user)
    if not visible(db, user).filter(Project.id == project_id).first():
        raise HTTPException(404, "未找到可访问项目")
    pdf = CostDashboardService(db).export_dashboard_pdf(project_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="project-cost-{project_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
