"""车间领料成本桥接 API：/api/v1/workshop-material-cost。"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from app.api import deps
from app.core import security
from app.models.user import User
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.schemas.workshop_material_cost_bridge import (
    QuotaUpsertIn,
    IssueCreateIn,
    ReturnCreateIn,
    OverIssueDecideIn,
    PostingIn,
    ReverseIn,
)
from app.services.workshop_material_cost_bridge import (
    quota,
    issue,
    returns,
    approval,
    posting,
    reconcile,
    dashboard,
    readiness,
)
from app.models.workshop_material_cost_bridge import (
    WmcIssue,
    WmcReturn,
    WmcBomQuota,
)


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    if not readiness.tables_ready(db):
        raise HTTPException(
            503,
            "车间材料成本桥接表未安装，请执行 20261228_workshop_material_cost_bridge 迁移",
        )
    if getattr(user, "tenant_id", None) is None and not getattr(
        user, "is_superuser", False
    ):
        raise HTTPException(403, "缺少租户上下文")


router = APIRouter(
    prefix="/workshop-material-cost",
    tags=["车间材料成本桥接"],
    dependencies=[
        Depends(security.require_permission("workshop_material:read")),
        Depends(ready),
    ],
)
Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _call(db, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except ValueError as exc:
        db.rollback()
        msg = str(exc)
        code = 422
        if "OVER_ISSUE_BLOCKED" in msg:
            code = 409
        if "不存在" in msg:
            code = 404
        raise HTTPException(code, msg) from exc


def _tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "超级管理员请切换到具体租户上下文")
    return int(user.tenant_id)


@router.get("/dashboard")
def get_dashboard(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, dashboard.summary, user, month)


@router.post(
    "/quotas",
    dependencies=[Depends(security.require_permission("workshop_material:manage"))],
)
def upsert_quotas(payload: QuotaUpsertIn, db: Session = Database, user: User = Actor):
    rows = _call(db, quota.upsert_quotas, user, payload)
    return {
        "items": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "work_order_id": r.work_order_id,
                "material_id": r.material_id,
                "material_code": r.material_code,
                "planned_qty": r.planned_qty,
                "standard_unit_price": r.standard_unit_price,
                "loss_rate_limit": r.loss_rate_limit,
            }
            for r in rows
        ]
    }


@router.get("/quotas")
def get_quotas(
    project_id: Optional[int] = None,
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    tid = _tenant_id(user)
    q = db.query(WmcBomQuota).filter_by(tenant_id=tid, is_active=True)
    if project_id:
        q = q.filter_by(project_id=project_id)
    q = apply_keyword_filter(
        q, WmcBomQuota, keyword, ["material_code", "material_name"]
    )
    total = q.count()
    rows = apply_pagination(
        q.order_by(WmcBomQuota.id), pagination.offset, pagination.limit
    ).all()
    items = [
        {
            "id": r.id,
            "project_id": r.project_id,
            "work_order_id": r.work_order_id,
            "material_id": r.material_id,
            "material_code": r.material_code,
            "material_name": r.material_name,
            "planned_qty": r.planned_qty,
            "unit": r.unit,
            "standard_unit_price": r.standard_unit_price,
            "loss_rate_limit": r.loss_rate_limit,
        }
        for r in rows
    ]
    return pagination.to_response(items, total)


@router.post(
    "/issues",
    dependencies=[Depends(security.require_permission("workshop_material:manage"))],
)
def create_issue(payload: IssueCreateIn, db: Session = Database, user: User = Actor):
    return _call(db, issue.create_issue, user, payload)


@router.get("/issues")
def list_issues(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    tid = _tenant_id(user)
    q = db.query(WmcIssue).filter_by(tenant_id=tid)
    if project_id:
        q = q.filter_by(project_id=project_id)
    if status:
        q = q.filter_by(status=status)
    q = apply_keyword_filter(q, WmcIssue, keyword, ["doc_no", "remark"])
    total = q.count()
    rows = apply_pagination(
        q.order_by(WmcIssue.id.desc()), pagination.offset, pagination.limit
    ).all()
    items = [issue.serialize_issue(db, row) for row in rows]
    return pagination.to_response(items, total)


@router.get("/issues/{issue_id}")
def get_issue(issue_id: int, db: Session = Database, user: User = Actor):
    tid = _tenant_id(user)
    data = issue.get_issue(db, tid, issue_id)
    if not data:
        raise HTTPException(404, "领料单不存在")
    return data


@router.post(
    "/returns",
    dependencies=[Depends(security.require_permission("workshop_material:manage"))],
)
def create_return(payload: ReturnCreateIn, db: Session = Database, user: User = Actor):
    return _call(db, returns.create_return, user, payload)


@router.get("/returns")
def list_returns(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    keyword: str = Query("", max_length=50),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    tid = _tenant_id(user)
    q = db.query(WmcReturn).filter_by(tenant_id=tid)
    if project_id:
        q = q.filter_by(project_id=project_id)
    if status:
        q = q.filter_by(status=status)
    q = apply_keyword_filter(q, WmcReturn, keyword, ["doc_no", "remark"])
    total = q.count()
    rows = apply_pagination(
        q.order_by(WmcReturn.id.desc()), pagination.offset, pagination.limit
    ).all()
    items = [returns.serialize_return(db, row) for row in rows]
    return pagination.to_response(items, total)


@router.get("/over-issues")
def list_over_issues(
    status: Optional[str] = None,
    project_id: Optional[int] = None,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    tid = _tenant_id(user)
    rows = approval.list_over_issues(db, tid, status=status, project_id=project_id)
    total = len(rows)
    page = rows[pagination.offset : pagination.offset + pagination.limit]
    items = [approval.serialize_over_issue(r) for r in page]
    return pagination.to_response(items, total)


@router.post(
    "/over-issues/{over_id}/decide",
    dependencies=[Depends(security.require_permission("workshop_material:approve"))],
)
def decide_over_issue(
    over_id: int,
    payload: OverIssueDecideIn,
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, approval.decide_over_issue, user, over_id, payload)


@router.post(
    "/postings",
    dependencies=[Depends(security.require_permission("workshop_material:manage"))],
)
def create_posting(payload: PostingIn, db: Session = Database, user: User = Actor):
    return _call(db, posting.post_cost, user, payload)


@router.post(
    "/postings/{posting_id}/reverse",
    dependencies=[Depends(security.require_permission("workshop_material:manage"))],
)
def reverse_posting(
    posting_id: int,
    payload: ReverseIn,
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, posting.reverse_cost, user, posting_id, payload)


@router.get("/postings")
def list_postings(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    tid = _tenant_id(user)
    rows = posting.list_postings(db, tid, project_id=project_id, status=status)
    total = len(rows)
    page = rows[pagination.offset : pagination.offset + pagination.limit]
    items = [
        {
            "id": r.id,
            "posting_no": r.posting_no,
            "origin_key": r.origin_key,
            "project_id": r.project_id,
            "work_order_id": r.work_order_id,
            "period": r.period,
            "kind": r.kind,
            "status": r.status,
            "amount": r.amount,
            "cost_date": r.cost_date,
            "project_cost_id": r.project_cost_id,
            "note": r.note,
        }
        for r in page
    ]
    return pagination.to_response(items, total)


@router.get("/variance")
def get_variance(
    project_id: Optional[int] = None,
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Database,
    user: User = Actor,
):
    return _call(db, reconcile.variance_board, user, project_id, month)


@router.get("/export/ipo")
def export_ipo(
    fmt: str = Query("csv", pattern="^(csv|json)$"),
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Database,
    user: User = Actor,
):
    try:
        content, media, filename = reconcile.export_ipo_workbook(
            db, user, fmt=fmt, month=month
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if fmt == "json":
        return Response(
            content=content if isinstance(content, (bytes, str)) else str(content),
            media_type=media,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )
    data = content.encode("utf-8-sig") if isinstance(content, str) else content
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
