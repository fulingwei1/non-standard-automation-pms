"""由已授权项目原单实时构建售前知识档案，不复制客户资料、不按客户名称关联。"""

from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, inspect, or_
from sqlalchemy.orm import Session

from app.common.query_filters import (
    apply_keyword_filter,
    apply_pagination,
    build_keyword_conditions,
)
from app.core.auth import check_permission
from app.models.acceptance import AcceptanceIssue, AcceptanceOrder
from app.models.material import BomHeader, BomItem
from app.models.project import Project, ProjectCost
from app.models.project.document import ProjectDocument
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.models.standard_cost import StandardCost
from app.models.timesheet import Timesheet
from app.models.user import User
from app.modules.presale.models.core import PresaleSolution, PresaleSupportTicket
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from app.services.cost.cost_basis import actual_project_cost_filter
from app.services.data_scope import DataScopeService
from app.services.tenant_module_service import TenantModuleService


# scripts/seed_complete_demo_data.py 为演示项目和采购单使用专用编码。
# 不根据产品名称含“测试”推断来源，真实测试设备同样需要参与核价。
DEMO_PROJECT_PREFIX = "DEMO26-PRJ-"
DEMO_PURCHASE_PREFIX = "DEMO26-PO-"


def seeded_project(project):
    return (project.project_code or "").strip().upper().startswith(DEMO_PROJECT_PREFIX)


def business_projects(query):
    return query.filter(
        ~func.upper(func.trim(Project.project_code)).startswith(DEMO_PROJECT_PREFIX)
    )


def tenant(model, user):
    if user.tenant_id is None and not user.is_superuser:
        raise HTTPException(403, "当前用户未关联租户")
    return model.tenant_id == user.tenant_id


def enabled(db, user, *modules):
    if user.is_superuser or not modules:
        return True
    if user.tenant_id is None:
        return False
    service = TenantModuleService(db)
    return all(service.is_module_enabled(user.tenant_id, code) for code in modules)


def require_modules(db, user, *names):
    for name in names:
        if not enabled(db, user, name):
            raise HTTPException(403, "当前业务模块未开通：" + name)


READ_MODULES = {
    "project:read": ("project",),
    "project:create": ("project",),
    "acceptance:read": ("project", "acceptance"),
    "cost:read": ("project", "cost-finance"),
    "timesheet:read": ("performance-hr",),
    "purchase:read": ("project", "procurement", "bom-material"),
}


def allowed(db, user, code):
    return check_permission(user, code, db) and enabled(
        db, user, *READ_MODULES.get(code, ())
    )


def library_permissions(db, user):
    cost = allowed(db, user, "cost:read")
    archive = allowed(db, user, "project:read") and allowed(db, user, "knowledge:read")
    return dict(
        archive=archive,
        cost=cost,
        price=cost and allowed(db, user, "quote:create"),
        purchase=cost and allowed(db, user, "purchase:read"),
        bom=archive and enabled(db, user, "bom-material"),
        line_history=archive
        and cost
        and allowed(db, user, "timesheet:read")
        and allowed(db, user, "acceptance:read"),
        link=archive and allowed(db, user, "knowledge:write"),
    )


def visible_projects(db, user):
    # 早期档案未填启用标记。只补充有明确、同租户公开案例关联的旧项目。
    known = (
        db.query(PresaleKnowledgeCase.id)
        .filter(
            tenant(PresaleKnowledgeCase, user),
            PresaleKnowledgeCase.source_project_id == Project.id,
            PresaleKnowledgeCase.is_public.is_(True),
        )
        .exists()
    )
    query = db.query(Project).filter(
        tenant(Project, user),
        or_(
            Project.is_active.is_(True),
            Project.is_archived.is_(True),
            Project.is_active.is_(None) & known,
        ),
    )
    return DataScopeService.filter_projects_by_scope(db, query, user)


def require_project(db, user, project_id):
    row = visible_projects(db, user).filter(Project.id == project_id).first()
    if not row:
        raise HTTPException(404, "项目不存在或不在可见范围")
    return row


def require_ticket(db, user, ticket_id):
    row = (
        db.query(PresaleSupportTicket)
        .filter(
            tenant(PresaleSupportTicket, user), PresaleSupportTicket.id == ticket_id
        )
        .first()
    )
    if not row or (
        not user.is_superuser
        and user.id
        not in (row.applicant_id, row.assignee_id, row.pm_user_id, row.created_by)
        and not allowed(db, user, "presale:manage")
    ):
        raise HTTPException(404, "售前工单不存在或不可访问")
    return row


def project_card(p):
    return dict(
        id=p.id,
        code=p.project_code,
        name=p.project_name,
        stage=p.stage,
        industry=p.industry,
        equipment=p.product_category,
        archived=bool(p.is_archived),
        seeded=seeded_project(p),
        legacy=p.is_active is None and not p.is_archived,
    )


def visible_case_rule(db, user):
    """经复盘入库的案例只跟随原项目权限，不进入通用公开检索和外部模型。"""
    public = PresaleKnowledgeCase.is_public.is_(True)
    from app.modules.presale.models.lifecycle import PresaleFlow

    if not inspect(db.connection()).has_table(PresaleFlow.__tablename__):
        return public
    archived = (
        db.query(PresaleFlow.id)
        .filter(
            tenant(PresaleFlow, user),
            PresaleFlow.project_id == PresaleKnowledgeCase.source_project_id,
            PresaleFlow.case_id == PresaleKnowledgeCase.id,
            PresaleFlow.status == "CLOSED",
        )
        .exists()
    )
    return or_(public, archived)


def search_projects(
    db: Session,
    user: User,
    pagination,
    keyword=None,
    equipment=None,
    completed=False,
    check_samples=False,
):
    query = visible_projects(db, user)
    if check_samples:
        from . import line_history

        line_history.guard(db, user)
        if pagination.limit > 20:
            from app.common.pagination import get_pagination_params

            # 每个项目交叉核对原单，限在小批次内，按返回页码接续。
            pagination = get_pagination_params(page=pagination.page, page_size=20)
        query = query.filter(
            or_(
                Project.is_archived.is_(True),
                Project.stage == "S9",
                Project.status == "COMPLETED",
            )
        )
    elif completed:
        query = query.filter(or_(Project.is_archived.is_(True), Project.stage == "S9"))
    if equipment:
        query = apply_keyword_filter(
            query, Project, equipment, ["product_category", "project_name"]
        )
    if keyword:
        case_ids = apply_keyword_filter(
            db.query(PresaleKnowledgeCase.source_project_id).filter(
                tenant(PresaleKnowledgeCase, user),
                visible_case_rule(db, user),
            ),
            PresaleKnowledgeCase,
            keyword,
            ["case_name", "technical_highlights", "lessons_learned", "project_summary"],
        )
        solutions = apply_keyword_filter(
            db.query(PresaleSolution.project_id).filter(
                tenant(PresaleSolution, user),
                PresaleSolution.review_status == "APPROVED",
            ),
            PresaleSolution,
            keyword,
            ["name", "solution_overview", "test_type"],
        )
        query = query.filter(
            or_(
                *build_keyword_conditions(
                    Project,
                    keyword,
                    [
                        "project_code",
                        "project_name",
                        "product_category",
                        "industry",
                        "requirements",
                    ],
                ),
                Project.id.in_(case_ids),
                Project.id.in_(solutions),
            )
        )
    total = query.count()
    rows = apply_pagination(
        query.order_by(Project.updated_at.desc(), Project.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    result = [project_card(p) for p in rows]
    if check_samples:
        for project, item in zip(rows, result):
            item["readiness"] = line_history.readiness(db, user, project)
    return pagination.to_response(result, total)


def active_bom(db, user):
    return (
        db.query(BomItem, BomHeader)
        .join(BomHeader, BomHeader.id == BomItem.bom_id)
        .filter(
            tenant(BomHeader, user),
            tenant(BomItem, user),
            ~BomHeader.project_id.in_(
                db.query(Project.id).filter(
                    tenant(Project, user),
                    func.upper(func.trim(Project.project_code)).startswith(
                        DEMO_PROJECT_PREFIX
                    ),
                )
            ),
            BomHeader.status == "RELEASED",
            BomHeader.is_latest.is_(True),
            BomItem.quantity > 0,
        )
    )


def valid_purchases(db, user):
    # 只引用已实际收货的人民币采购行。仅靠同名物料或同一客户不能确定成本。
    return (
        db.query(PurchaseOrderItem, PurchaseOrder)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
        .filter(
            tenant(PurchaseOrder, user),
            tenant(PurchaseOrderItem, user),
            ~func.upper(func.trim(PurchaseOrder.order_no)).startswith(
                DEMO_PURCHASE_PREFIX
            ),
            PurchaseOrder.project_id.in_(
                business_projects(visible_projects(db, user)).with_entities(Project.id)
            ),
            PurchaseOrder.currency == "CNY",
            PurchaseOrder.order_date <= date.today(),
            PurchaseOrder.status.in_(
                [
                    "RECEIVED",
                    "PARTIAL_RECEIVED",
                    "PARTIALLY_RECEIVED",
                    "COMPLETED",
                    "CLOSED",
                ]
            ),
            PurchaseOrderItem.received_qty
            > func.coalesce(PurchaseOrderItem.rejected_qty, 0),
            PurchaseOrderItem.unit_price > 0,
            ~func.coalesce(PurchaseOrderItem.status, "").in_(["REJECTED", "CANCELLED"]),
        )
    )


def valid_standards(db, user):
    today = date.today()
    return db.query(StandardCost).filter(
        # TEN-03 标准成本允许系统共享默认项；只有具备来源说明的共享采购记录可定价。
        or_(
            (tenant(StandardCost, user) & StandardCost.tenant_id.isnot(None)),
            (
                StandardCost.tenant_id.is_(None)
                & (StandardCost.cost_source == "PURCHASE_HISTORY")
                & (func.length(func.trim(StandardCost.source_description)) > 0)
            ),
        ),
        StandardCost.cost_source != "HISTORICAL_QUOTE",
        ~func.upper(func.coalesce(StandardCost.source_description, "")).contains(
            DEMO_PURCHASE_PREFIX
        ),
        ~func.upper(func.trim(StandardCost.cost_code)).startswith("DEMO26-"),
        StandardCost.is_active.is_(True),
        StandardCost.currency == "CNY",
        StandardCost.standard_cost > 0,
        StandardCost.effective_date <= today,
        or_(StandardCost.expiry_date.is_(None), StandardCost.expiry_date >= today),
    )


def purchase_info(item, order):
    return dict(
        id=item.id,
        code=item.material_code,
        name=item.material_name,
        specification=item.specification,
        unit=item.unit,
        price=str(item.unit_price),
        reference=f"{order.order_no} · 第{item.item_no}行",
        date=str(order.order_date),
        project_id=order.project_id,
        material_id=item.material_id,
    )


def standard_info(item):
    return dict(
        id=item.id,
        code=item.cost_code,
        name=item.cost_name,
        specification=item.specification,
        unit=item.unit,
        price=str(item.standard_cost),
        category=item.cost_category,
        reference=f"{item.cost_code} · V{item.version}"
        + (" · 共享采购历史" if item.tenant_id is None else ""),
        origin=item.cost_source,
        shared=item.tenant_id is None,
        date=str(item.effective_date),
        expiry=str(item.expiry_date) if item.expiry_date else None,
    )


def same_material(line, item):
    if not line.unit or line.unit != item.unit:
        return False
    if line.material_id and getattr(item, "material_id", None):
        if line.material_id != item.material_id:
            return False
    elif line.material_code != getattr(item, "material_code", None):
        return False
    return (line.specification or "").strip() == (item.specification or "").strip()


def standard_matches(line, item):
    return (
        line.unit == item.unit
        and (
            line.material_code == item.cost_code or line.material_name == item.cost_name
        )
        and (line.specification or "").strip() == (item.specification or "").strip()
    )


def price_options(db, user, pagination, keyword, source):
    if source == "purchase":
        if not allowed(db, user, "purchase:read"):
            raise HTTPException(403, "无采购价格查看权限")
        q = apply_keyword_filter(
            valid_purchases(db, user),
            PurchaseOrderItem,
            keyword,
            ["material_code", "material_name", "specification"],
        )
        q = q.order_by(PurchaseOrder.order_date.desc(), PurchaseOrderItem.id.desc())
        encode = lambda pair: purchase_info(*pair)
    else:
        q = apply_keyword_filter(
            valid_standards(db, user),
            StandardCost,
            keyword,
            ["cost_code", "cost_name", "specification"],
        )
        q = q.order_by(StandardCost.effective_date.desc(), StandardCost.id.desc())
        encode = standard_info
    total = q.count()
    return pagination.to_response(
        [
            encode(row)
            for row in apply_pagination(q, pagination.offset, pagination.limit)
        ],
        total,
    )


def dossier(db: Session, user: User, project_id: int):
    p = require_project(db, user, project_id)

    def related(model):
        return db.query(model).filter(tenant(model, user), model.project_id == p.id)

    cases = (
        db.query(PresaleKnowledgeCase)
        .filter(
            tenant(PresaleKnowledgeCase, user),
            PresaleKnowledgeCase.source_project_id == p.id,
            visible_case_rule(db, user),
        )
        .all()
    )
    result = dict(
        project=project_card(p),
        can_link=allowed(db, user, "knowledge:write"),
        requirements=p.requirements,
        description=p.description,
        cases=[
            dict(
                id=c.id,
                name=c.case_name,
                summary=c.project_summary,
                highlights=c.technical_highlights,
                lessons=c.lessons_learned,
            )
            for c in cases
        ],
        solutions=[
            dict(
                id=s.id,
                number=s.solution_no,
                name=s.name,
                version=s.version,
                overview=s.solution_overview,
                spec=s.technical_spec,
            )
            for s in related(PresaleSolution)
            .filter(PresaleSolution.review_status == "APPROVED")
            .order_by(PresaleSolution.id.desc())
        ],
        documents=None,
        hours=None,
        issues=None,
        actual_cost=None,
        purchases=None,
        bom=[],
    )
    result["can_sample"] = library_permissions(db, user)["line_history"]
    if allowed(db, user, "document:read"):
        result["documents"] = [
            dict(
                id=d.id,
                name=d.doc_name,
                number=d.doc_no,
                version=d.version,
                status=d.status,
            )
            for d in related(ProjectDocument)
        ]
    if allowed(db, user, "timesheet:read"):
        hours = (
            related(Timesheet)
            .filter(Timesheet.status == "APPROVED", Timesheet.rd_project_id.is_(None))
            .with_entities(func.sum(Timesheet.hours))
            .scalar()
        )
        result["hours"] = str(hours) if hours is not None else None
    if allowed(db, user, "acceptance:read"):
        result["issues"] = [
            dict(
                id=i.id,
                number=i.issue_no,
                title=i.title,
                status=i.status,
                solution=i.solution,
                order=a.order_no,
                kind=a.acceptance_type,
            )
            for i, a in db.query(AcceptanceIssue, AcceptanceOrder)
            .join(AcceptanceOrder, AcceptanceOrder.id == AcceptanceIssue.order_id)
            .filter(
                tenant(AcceptanceOrder, user),
                tenant(AcceptanceIssue, user),
                AcceptanceOrder.project_id == p.id,
            )
            .order_by(AcceptanceIssue.id.desc())
        ]
    may_cost = allowed(db, user, "cost:read")
    may_buy = may_cost and allowed(db, user, "purchase:read")
    if may_cost:
        amount = (
            related(ProjectCost)
            .filter(actual_project_cost_filter())
            .with_entities(func.sum(ProjectCost.amount))
            .scalar()
        )
        result["actual_cost"] = str(amount) if amount is not None else None
    if may_cost and allowed(db, user, "knowledge:read"):
        from app.modules.presale.models.lifecycle import PresaleFlow

        if inspect(db.connection()).has_table(PresaleFlow.__tablename__):
            flow = (
                related(PresaleFlow)
                .filter(
                    PresaleFlow.status == "CLOSED",
                    PresaleFlow.case_id.in_([c.id for c in cases]),
                )
                .one_or_none()
            )
            snapshot = flow.data.get("feedback") if flow else None
            if snapshot:
                result["reviewed_cost"] = {
                    key: snapshot.get(key)
                    for key in (
                        "case_id",
                        "at",
                        "actual_total_cost",
                        "quote_cost",
                        "cost_deviation",
                        "actual_margin",
                    )
                }
                result["reviewed_cost"]["changed"] = (
                    amount is None or amount != Decimal(snapshot["actual_total_cost"])
                )
                if allowed(db, user, "timesheet:read"):
                    result["reviewed_cost"].update(
                        approved_hours=snapshot["approved_hours"],
                        estimated_hours=snapshot["estimated_hours"],
                    )
    if may_buy:
        result["purchases"] = [
            purchase_info(i, o)
            for i, o in valid_purchases(db, user)
            .filter(PurchaseOrder.project_id == p.id)
            .order_by(PurchaseOrder.order_date.desc(), PurchaseOrderItem.id.desc())
        ]
    if not enabled(db, user, "bom-material"):
        return result
    rows = (
        active_bom(db, user)
        .filter(BomHeader.project_id == p.id)
        .order_by(BomHeader.id, BomItem.item_no)
        .all()
    )
    codes = {i.material_code for i, _ in rows}
    ids = {i.material_id for i, _ in rows if i.material_id}
    names = {i.material_name for i, _ in rows}
    purchases = (
        valid_purchases(db, user)
        .filter(
            or_(
                PurchaseOrderItem.material_id.in_(ids),
                PurchaseOrderItem.material_code.in_(codes),
            )
        )
        .order_by(PurchaseOrder.order_date.desc(), PurchaseOrderItem.id.desc())
        .all()
        if may_buy and rows
        else []
    )
    standards = (
        valid_standards(db, user)
        .filter(
            or_(StandardCost.cost_code.in_(codes), StandardCost.cost_name.in_(names))
        )
        .order_by(StandardCost.effective_date.desc(), StandardCost.id.desc())
        .all()
        if may_cost and rows
        else []
    )
    for line, bom in rows:
        po = next(
            (purchase_info(i, o) for i, o in purchases if same_material(line, i)), None
        )
        std = next(
            (standard_info(i) for i in standards if standard_matches(line, i)), None
        )
        result["bom"].append(
            dict(
                id=line.id,
                number=bom.bom_no,
                version=bom.version,
                code=line.material_code,
                name=line.material_name,
                specification=line.specification,
                unit=line.unit,
                quantity=str(line.quantity),
                purchase=po,
                standard=std,
                kind=line.source_type,
            )
        )
    return result


def unlinked_cases(db, user, pagination, keyword):
    case = PresaleKnowledgeCase
    query = db.query(case).filter(
        tenant(case, user), case.is_public.is_(True), case.source_project_id.is_(None)
    )
    query = apply_keyword_filter(
        query, case, keyword, ["case_name", "industry", "equipment_type"]
    )
    rows = apply_pagination(
        query.order_by(case.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            dict(
                id=row.id,
                name=row.case_name,
                industry=row.industry,
                equipment=row.equipment_type,
                summary=row.project_summary,
            )
            for row in rows
        ],
        query.count(),
    )


def link_case(db, user, project_id, case_id):
    """仅关联本租户未绑定的可见案例，已有来源禁止覆盖。"""
    import logging

    project = require_project(db, user, project_id)
    case = PresaleKnowledgeCase
    q = db.query(case).filter(
        tenant(case, user), case.id == case_id, case.is_public.is_(True)
    )
    changed = q.filter(case.source_project_id.is_(None)).update(
        {case.source_project_id: project.id}, synchronize_session=False
    )
    if not changed:
        old = q.populate_existing().first()
        if not old:
            raise HTTPException(404, "案例不存在或不可访问")
        if old.source_project_id != project.id:
            raise HTTPException(409, "该案例已有来源项目，未覆盖原关联")
    else:
        db.commit()
        logging.getLogger(__name__).info(
            "售前案例关联 project_id=%s case_id=%s user_id=%s",
            project_id,
            case_id,
            user.id,
        )
    return {"project_id": project_id, "case_id": case_id, "linked": bool(changed)}
