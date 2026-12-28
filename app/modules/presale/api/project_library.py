"""售前历史项目检索与有据核价。"""

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api import deps
from app.core import security
from app.models.user import User
from app.common.pagination import get_pagination_query, PaginationParams
from app.common.query_filters import apply_pagination
from app.modules.presale.models.presale_ai_quotation import PresaleAIQuotation
from app.modules.presale.services import project_library as library
from app.modules.presale.services import costed_quote as costs
from app.modules.presale.services import line_history
from app.services.cost.documents import save as store_document

router = APIRouter(
    prefix="/project-library",
    tags=["历史项目与成本核价"],
    dependencies=[Depends(deps.require_module("sales"))],
)
reader = security.require_permission("knowledge:read")
cost_reader = security.require_permission("cost:read")
creator = security.require_permission("quote:create")


@router.get("/capabilities")
def capabilities(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    if current_user.tenant_id is None and not current_user.is_superuser:
        raise HTTPException(403, "当前用户未关联租户")
    return library.library_permissions(db, current_user)


@router.get(
    "/projects", dependencies=[Depends(security.require_permission("project:read"))]
)
def projects(
    keyword: str = Query("", max_length=120),
    equipment: str = Query("", max_length=50),
    completed: bool = False,
    check_samples: bool = False,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(reader),
):
    library.require_modules(db, current_user, "project")
    return library.search_projects(
        db,
        current_user,
        pagination,
        keyword.strip(),
        equipment.strip(),
        completed,
        check_samples,
    )


@router.get(
    "/projects/{project_id}",
    dependencies=[Depends(security.require_permission("project:read"))],
)
def details(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(reader),
):
    library.require_modules(db, current_user, "project")
    return library.dossier(db, current_user, project_id)


@router.get("/prices")
def prices(
    source: Literal["purchase", "standard"],
    keyword: str = Query("", max_length=100),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(cost_reader),
):
    library.require_modules(db, current_user, "project", "cost-finance")
    return library.price_options(db, current_user, pagination, keyword.strip(), source)


@router.post("/preview", dependencies=[Depends(creator)])
def preview(
    request: costs.CostRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(cost_reader),
):
    library.require_modules(db, current_user, "project", "cost-finance")
    try:
        return costs.calculate(db, current_user, request)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/drafts", status_code=201, dependencies=[Depends(creator)])
def save(
    request: costs.SaveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(cost_reader),
):
    library.require_modules(db, current_user, "project", "cost-finance")
    try:
        saved = costs.save_draft(db, current_user, request)
        db.commit()
        return saved
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/drafts", dependencies=[Depends(creator)])
def drafts(
    ticket_id: int,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(cost_reader),
):
    library.require_modules(db, current_user, "project", "cost-finance")
    library.require_ticket(db, current_user, ticket_id)
    q = db.query(PresaleAIQuotation).filter(
        library.tenant(PresaleAIQuotation, current_user),
        PresaleAIQuotation.created_by == current_user.id,
        PresaleAIQuotation.presale_ticket_id == ticket_id,
        PresaleAIQuotation.ai_model == costs.MODEL,
    )
    total = q.count()
    items = []
    for row in apply_pagination(
        q.order_by(PresaleAIQuotation.id.desc()), pagination.offset, pagination.limit
    ):
        snapshot = costs.get_snapshot(db, row)
        items.append(
            dict(
                id=row.id,
                number=row.quotation_number,
                status=row.status.value,
                created_at=row.created_at,
                **snapshot["calculation"],
            )
        )
    return pagination.to_response(items, total)


@router.get("/tickets", dependencies=[Depends(creator)])
def tickets(
    keyword: str = Query("", max_length=100),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(cost_reader),
):
    """只列出本人可参与核价的工单，避免手工输入内部 ID。"""
    library.require_modules(db, current_user, "project", "cost-finance")
    from sqlalchemy import or_
    from app.common.query_filters import apply_keyword_filter
    from app.modules.presale.models.core import PresaleSupportTicket as Ticket

    q = db.query(Ticket).filter(library.tenant(Ticket, current_user))
    if not current_user.is_superuser and not library.allowed(
        db, current_user, "presale:manage"
    ):
        q = q.filter(
            or_(
                Ticket.applicant_id == current_user.id,
                Ticket.assignee_id == current_user.id,
                Ticket.pm_user_id == current_user.id,
                Ticket.created_by == current_user.id,
            )
        )
    q = apply_keyword_filter(q, Ticket, keyword.strip(), ["ticket_no", "title"])
    items = apply_pagination(
        q.order_by(Ticket.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            dict(
                id=t.id,
                number=t.ticket_no,
                title=t.title,
                opportunity_id=t.opportunity_id,
            )
            for t in items
        ],
        q.count(),
    )


case_permissions = [
    Depends(reader),
    Depends(security.require_permission("project:read")),
]
writer = security.require_permission("knowledge:write")


@router.get("/unlinked-cases", dependencies=case_permissions)
def unlinked_cases(
    keyword: str = Query("", max_length=120),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(writer),
):
    library.require_modules(db, current_user, "project")
    return library.unlinked_cases(db, current_user, pagination, keyword.strip())


@router.post("/projects/{project_id}/cases/{case_id}", dependencies=case_permissions)
def link_case(
    project_id: int,
    case_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(writer),
):
    library.require_modules(db, current_user, "project")
    return library.link_case(db, current_user, project_id, case_id)


@router.get("/projects/{project_id}/cost-sample", dependencies=[Depends(reader)])
def read_sample(
    project_id: int,
    db: Session = Depends(deps.get_db),
    user: User = Depends(cost_reader),
):
    return line_history.details(db, user, project_id)


@router.post("/projects/{project_id}/cost-sample", dependencies=[Depends(writer)])
def capture_sample(
    project_id: int,
    form: line_history.Capture,
    db: Session = Depends(deps.get_db),
    user: User = Depends(cost_reader),
):
    return store_document(db, user, line_history.capture, project_id, form)


@router.post(
    "/projects/{project_id}/cost-sample/{sample_id}/verify",
    dependencies=[Depends(security.require_permission("cost:manage"))],
)
def verify_sample(
    project_id: int,
    sample_id: int,
    form: line_history.Review,
    db: Session = Depends(deps.get_db),
    user: User = Depends(cost_reader),
):
    """标记历史样本可供参考，不生成财务凭证或批准正式报价。"""
    return store_document(db, user, line_history.verify, project_id, sample_id, form)


@router.post("/line-experience", dependencies=[Depends(reader), Depends(creator)])
def line_experience(
    form: line_history.Lookup,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(cost_reader),
):
    return line_history.lookup(db, user, form, pagination)
