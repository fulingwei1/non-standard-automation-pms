"""售前项目流程：业务动作和原单读取均在当前用户授权范围内执行。"""

from __future__ import annotations

import json
import shutil
from typing import Literal
from urllib.parse import quote as quote_filename

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.core.sales_permissions import can_manage_sales_opportunity
from app.models.sales import Contract, Opportunity
from app.models.project import Customer
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket
from app.modules.presale.models.lifecycle import (
    PresaleEvent,
    PresaleFlow,
    PresaleSource,
)
from app.modules.presale.services.lifecycle import (
    access,
    commands,
    commerce,
    delivery,
    engineering,
    exports,
    intake,
    local_ai,
    planning,
    requirements,
    workflow,
)
from app.modules.presale.services.project_library import tenant, require_project
from app.services.sales.sales_scope import apply_owner_scope, resolve_sales_scope
from app.modules.presale.services.project_library import require_modules as _modules

Current = Depends(security.get_current_active_user)
Database = Depends(deps.get_db)


def _ready(db: Session = Database):
    inspector = inspect(db.connection())
    if not all(
        inspector.has_table(m.__tablename__)
        for m in (PresaleFlow, PresaleSource, PresaleEvent)
    ):
        raise HTTPException(
            503, "当前环境尚未安装售前流程表，请先执行 20261221_presale_flow 迁移"
        )


router = APIRouter(
    prefix="/flows",
    tags=["售前交付流程"],
    dependencies=[Depends(deps.require_module("sales")), Depends(_ready)],
)


@router.get("/capabilities")
def capabilities(db: Session = Database, current_user: User = Current):
    return dict(
        permissions=access.entry_permissions(db, current_user),
        max_pages=intake.MAX_PAGES,
        model=local_ai.MODEL,
        ai_available=local_ai.available(),
        ocr=bool(shutil.which("tesseract")),
        pdf_images=bool(shutil.which("pdftoppm")),
        formats=sorted(intake.SAFE_TYPES),
        max_files=intake.MAX_FILES,
        max_file=intake.SOURCE_LIMIT,
        max_total=intake.TOTAL_LIMIT,
        policy=planning.margin_policy(100),
    )


@router.get("/tickets")
def tickets(
    keyword: str = Query("", max_length=100),
    only_review: bool = False,
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = Current,
):
    return access.visible_tickets(db, current_user, pagination, keyword, only_review)


@router.get("/inbox")
def inbox(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = Current,
):
    return workflow.inbox(db, current_user, pagination)


@router.get("/opportunities")
def opportunities(
    keyword: str = Query("", max_length=100),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = Current,
):
    access.demand(db, current_user, "quote:create", "opportunity:read")
    q = (
        db.query(Opportunity)
        .join(Customer, Opportunity.customer_id == Customer.id)
        .filter(
            tenant(Opportunity, current_user),
            tenant(Customer, current_user),
            Opportunity.stage != "LOST",
        )
    )
    q = apply_owner_scope(
        q, resolve_sales_scope(db, current_user), Opportunity.owner_id
    )
    q = apply_keyword_filter(q, Opportunity, keyword, ["opp_code", "opp_name"])
    rows = apply_pagination(
        q.order_by(Opportunity.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            dict(
                id=o.id,
                code=o.opp_code,
                name=o.opp_name,
                customer_id=o.customer_id,
                customer=o.customer.customer_name,
            )
            for o in rows
        ],
        q.count(),
    )


class NewTicket(BaseModel):
    opportunity_id: int | None = Field(default=None, gt=0)
    customer_name: str | None = Field(default=None, max_length=100)
    title: str = Field(min_length=2, max_length=190)


@router.post("/open")
def open_ticket(
    request: NewTicket, db: Session = Database, current_user: User = Current
):
    from .tickets.crud import create_ticket
    from app.schemas.presale import TicketCreate

    access.demand(db, current_user, "quote:create")
    opp = None
    provisional = (request.customer_name or "").strip() or None
    if request.opportunity_id:
        access.demand(db, current_user, "opportunity:read")
        opp = (
            db.query(Opportunity)
            .join(Customer, Opportunity.customer_id == Customer.id)
            .filter(
                tenant(Opportunity, current_user),
                tenant(Customer, current_user),
                Opportunity.id == request.opportunity_id,
            )
            .with_for_update()
            .first()
        )
        if not opp or not can_manage_sales_opportunity(db, current_user, opp):
            raise HTTPException(403, "商机不存在或无权发起询盘")
        if opp.stage == "LOST" or not opp.customer_id:
            raise HTTPException(422, "请先核对商机状态及客户")
        provisional = None
    elif not provisional:
        raise HTTPException(422, "请填写询盘客户标识或先选择商机")
    title = request.title.strip()
    if len(title) < 2:
        raise HTTPException(422, "请填写工单标题")
    previous = (
        db.query(PresaleSupportTicket)
        .filter(
            tenant(PresaleSupportTicket, current_user),
            PresaleSupportTicket.applicant_id == current_user.id,
            PresaleSupportTicket.opportunity_id == request.opportunity_id,
            PresaleSupportTicket.customer_name == provisional
            if not opp
            else PresaleSupportTicket.customer_id == opp.customer_id,
            PresaleSupportTicket.title == title,
            PresaleSupportTicket.ticket_type == "QUOTATION",
            ~PresaleSupportTicket.status.in_(["CANCELLED", "COMPLETED", "CLOSED"]),
        )
        .first()
    )
    if previous:
        return dict(id=previous.id, reused=True)
    new = create_ticket(
        ticket_in=TicketCreate(
            title=title,
            ticket_type="QUOTATION",
            opportunity_id=request.opportunity_id,
            customer_id=opp.customer_id if opp else None,
            customer_name=provisional,
        ),
        db=db,
        current_user=current_user,
    )
    return dict(id=new.id, reused=False)


@router.get("/managers")
def managers(
    keyword: str = Query("", max_length=64),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = Current,
):
    _modules(db, current_user, "project", "cost-finance", "bom-material")
    access.demand(db, current_user, "project:create", "cost:read", "contract:create")
    q = db.query(User).filter(tenant(User, current_user), User.is_active.is_(True))
    q = apply_keyword_filter(q, User, keyword, ["real_name", "username", "department"])
    rows = apply_pagination(q.order_by(User.id), pagination.offset, pagination.limit)
    return pagination.to_response(
        [
            dict(id=u.id, name=u.real_name or u.username, department=u.department)
            for u in rows
        ],
        q.count(),
    )


@router.get("/{ticket_id}")
def get_flow(ticket_id: int, db: Session = Database, current_user: User = Current):
    return workflow.view(db, current_user, ticket_id)


@router.post("/{ticket_id}/intake")
def read_sources(
    ticket_id: int,
    revision: int = Form(ge=0),
    key: str = Form(max_length=36),
    inquiry: str = Form("", max_length=24000),
    kinds: str = Form("[]", max_length=300),
    keep_source_ids: str = Form("[]", max_length=200),
    use_local_ai: bool = Form(True),
    files: list[UploadFile] | None = File(None),
    db: Session = Database,
    current_user: User = Current,
):
    access.ticket_for(db, current_user, ticket_id)
    access.demand(db, current_user, "quote:create")
    try:
        cmd = commands.Intake(
            revision=revision,
            key=key,
            inquiry=inquiry,
            use_local_ai=use_local_ai,
            keep_source_ids=json.loads(keep_source_ids),
        )
        uploads = files or []
        roles = json.loads(kinds)
        if (
            not isinstance(roles, list)
            or len(roles) != len(uploads)
            or len(uploads) + len(cmd.keep_source_ids) > intake.MAX_FILES
            or len(set(cmd.keep_source_ids)) != len(cmd.keep_source_ids)
        ):
            raise ValueError("请为每个文件指定资料类别，单次最多 8 份")
        sources = []
        if cmd.inquiry:
            source = intake.Source("客户询盘", "inquiry", cmd.inquiry.encode())
            source.add("询盘原文", cmd.inquiry, "原文")
            sources.append(source)
        size = 0
        for upload, kind in zip(uploads, roles):
            raw = upload.file.read(intake.SOURCE_LIMIT + 1)
            if not isinstance(kind, str):
                raise ValueError("资料类别无效")
            size += len(raw)
            if size > intake.TOTAL_LIMIT:
                raise ValueError("附件合计超过 30 MB")
            sources.append(intake.validate_source(upload.filename, kind, raw))
        if not sources and not cmd.keep_source_ids:
            raise ValueError("请填写客户描述或上传资料")
        token = workflow.digest(cmd, sources)
        replay = workflow.preflight(db, current_user, ticket_id, cmd, token)
        if replay:
            return replay
        if cmd.keep_source_ids:
            previous = access.workflow_for(db, current_user, ticket_id)
            active = (
                {s["id"] for s in previous.data["sources"] if s["name"] != "客户询盘"}
                if previous
                else set()
            )
            if not set(cmd.keep_source_ids) <= active:
                raise ValueError("只能沿用本工单当前版本的附件，请刷新资料清单")
            for sid in cmd.keep_source_ids:
                saved = workflow.source_for(db, current_user, ticket_id, sid)
                size += saved.size
                if size > intake.TOTAL_LIMIT:
                    raise ValueError("附件合计超过 30 MB")
                source = intake.validate_source(saved.name, saved.kind, saved.content)
                source.stored_id = sid
                sources.append(source)
        for source in sources:
            if not source.pieces:
                intake.parse(source)
        result = requirements.analyze(sources, cmd.use_local_ai)
    except ValidationError as exc:
        from app.modules.presale.services.validation import (
            message as validation_message,
        )

        raise HTTPException(422, validation_message(exc.errors()[0])) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)[:400]) from exc
    return workflow.execute(
        db,
        current_user,
        ticket_id,
        cmd,
        token,
        lambda session, user, ticket, flow, payload: engineering.store_intake(
            session, user, ticket, flow, payload, sources, result
        ),
    )


@router.get("/{ticket_id}/sources/{source_id}")
def source_file(
    ticket_id: int, source_id: int, db: Session = Database, current_user: User = Current
):
    row = workflow.source_for(db, current_user, ticket_id, source_id)
    return Response(
        content=row.content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote_filename(row.name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


def _context(db, user, ticket_id):
    ticket = access.ticket_for(db, user, ticket_id)
    flow = access.workflow_for(db, user, ticket_id)
    if not flow:
        raise HTTPException(404, "当前工单尚未提取需求")
    return ticket, flow


@router.get("/{ticket_id}/matches")
def recommend(ticket_id: int, db: Session = Database, current_user: User = Current):
    ticket, flow = _context(db, current_user, ticket_id)
    _modules(db, current_user, "project", "acceptance", "bom-material")
    access.demand(db, current_user, "knowledge:read", "project:read", "acceptance:read")
    engineering.expect(flow, "CONFIRMED", "PLANNED")
    return planning.matches(db, current_user, flow.data["confirmed"], ticket.project_id)


@router.post("/{ticket_id}/cost-preview")
def preview(
    ticket_id: int,
    cmd: commands.Cost,
    db: Session = Database,
    current_user: User = Current,
):
    ticket, flow = _context(db, current_user, ticket_id)
    access.owner_only(flow, current_user)
    _modules(db, current_user, "project", "cost-finance", "bom-material")
    if cmd.revision != flow.revision:
        raise HTTPException(409, "版本已变化，请刷新后核价")
    try:
        return engineering.cost(db, current_user, ticket, flow, cmd, preview=True)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{ticket_id}/pending-inquiry")
def pending_inquiry(
    ticket_id: int,
    db: Session = Database,
    current_user: User = Current,
):
    """列出方案物料中「待询价」行（无采购价、无标准成本）。"""
    from app.modules.presale.services import presale_rfq_bridge as rfq_bridge

    ticket, flow = _context(db, current_user, ticket_id)
    access.demand(db, current_user, "presale:rfq:read")
    plan = (flow.data or {}).get("plan") or {}
    return {
        "ticket_id": ticket.id,
        "items": rfq_bridge.collect_pending_from_plan(plan),
    }


@router.get("/{ticket_id}/rfqs")
def list_presale_rfqs(
    ticket_id: int,
    db: Session = Database,
    current_user: User = Current,
):
    """查看本工单关联的采购询比价进度。"""
    from app.modules.presale.services import presale_rfq_bridge as rfq_bridge

    _context(db, current_user, ticket_id)
    try:
        return {"items": rfq_bridge.list_ticket_rfqs(db, current_user, ticket_id)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/{ticket_id}/rfqs")
def create_presale_rfqs(
    ticket_id: int,
    body: commands.CreatePresaleRfqsBody,
    db: Session = Database,
    current_user: User = Current,
):
    """勾选待询价物料，一键发起/关联采购询比价单（ppf_rfqs）。"""
    from app.modules.presale.services import presale_rfq_bridge as rfq_bridge

    ticket, flow = _context(db, current_user, ticket_id)
    access.owner_only(flow, current_user)
    try:
        payload = rfq_bridge.CreatePresaleRfqsRequest.model_validate(
            body.model_dump()
        )
        items = rfq_bridge.create_rfqs_for_ticket(
            db, current_user, ticket.id, payload
        )
        return {"items": items}
    except ValidationError as exc:
        raise HTTPException(422, detail=exc.errors()) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/{ticket_id}/rfqs/{rfq_id}/apply")
def apply_presale_rfq(
    ticket_id: int,
    rfq_id: int,
    db: Session = Database,
    current_user: User = Current,
):
    """将定标供应商报价一键回填为核价行证据（source=rfq）。"""
    from app.modules.presale.services import presale_rfq_bridge as rfq_bridge

    ticket, flow = _context(db, current_user, ticket_id)
    access.owner_only(flow, current_user)
    try:
        return rfq_bridge.apply_awarded_quote(db, current_user, ticket.id, rfq_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{ticket_id}/exports/{kind}")
def export_saved_version(
    ticket_id: int,
    kind: Literal["proposal", "cost"],
    revision: int = Query(ge=1),
    db: Session = Database,
    current_user: User = Current,
):
    ticket, flow = _context(db, current_user, ticket_id)
    _modules(db, current_user, "bom-material")
    if (
        kind == "proposal"
        and flow.status in ("REVIEW", "ENGINEERED")
        and flow.owner_id != current_user.id
        and access.allowed(db, current_user, "presale:manage")
    ):
        # 独立评审人仅能导出与页面相同的技术用稿。核价表依然需要成本权限。
        access.demand(db, current_user, "presale:manage")
    else:
        access.demand(db, current_user, "cost:read")
        _modules(db, current_user, "cost-finance")
    if revision != flow.revision:
        raise HTTPException(409, "工单版本已变化，请先刷新确认")
    try:
        if kind == "cost":
            feedback = None
            if flow.status == "CLOSED":
                feedback = workflow.view(db, current_user, ticket_id)["data"].get(
                    "feedback"
                )
            contents = exports.cost_sheet(flow, ticket, feedback=feedback)
            suffix = "xlsx"
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            contents = exports.proposal(flow, ticket)
            suffix = "docx"
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(
        content=contents,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-{ticket_id}-r{flow.revision}.{suffix}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/{ticket_id}/handover")
def get_pack(ticket_id: int, db: Session = Database, current_user: User = Current):
    _modules(db, current_user, "project", "cost-finance", "bom-material")
    access.ticket_for(db, current_user, ticket_id)
    access.demand(db, current_user, "project:read", "cost:read")
    flow = access.workflow_for(db, current_user, ticket_id)
    if not flow or not flow.project_id:
        raise HTTPException(404, "尚无交接包")
    require_project(db, current_user, flow.project_id)
    return JSONResponse(
        delivery.pack_for(flow),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="handover-{ticket_id}.json"',
        },
    )


@router.get("/{ticket_id}/feedback")
def preview_feedback(
    ticket_id: int, db: Session = Database, current_user: User = Current
):
    _, flow = _context(db, current_user, ticket_id)
    _modules(
        db, current_user, "project", "acceptance", "cost-finance", "performance-hr"
    )
    try:
        return delivery.feedback_basis(db, current_user, flow)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _contract_from_quote(db, user, quote, version, cmd):
    from app.api.v1.endpoints.sales.contracts.basic import (
        ContractFromQuoteRequest,
        build_contract_from_quote,
    )

    result = build_contract_from_quote(
        db=db,
        current_user=user,
        skip_g3_validation=False,
        request=ContractFromQuoteRequest(
            quote_id=quote.id,
            quote_version_id=version.id,
            contract_name=cmd.name,
            payment_terms=cmd.payment_terms,
        ),
    )
    return db.get(Contract, result.id)


def _apply(db, user, ticket, flow, cmd):
    action = cmd.action
    if action in ("cost", "review-submit", "quote", "quote-submit", "handover"):
        _modules(db, user, "project", "cost-finance", "bom-material")
    if action in (
        "contract",
        "contract-submit",
        "register-signature",
        "withdraw",
        "decision",
    ):
        _modules(db, user, "project", "cost-finance")
    if action == "engineering":
        _modules(db, user, "bom-material")
    if action == "confirm":
        access.demand(db, user, "quote:create")
        engineering.confirm(db, user, ticket, flow, cmd)
    elif action == "link-opportunity":
        engineering.link_opportunity(db, user, ticket, flow, cmd)
    elif action == "plan":
        _modules(db, user, "project", "bom-material", "acceptance", "cost-finance")
        engineering.plan(db, user, ticket, flow, cmd)
    elif action == "cost":
        engineering.cost(db, user, ticket, flow, cmd)
    elif action == "review-submit":
        engineering.submit_engineering(db, user, ticket, flow)
    elif action == "engineering":
        from .proposals import complete_sales_assessment_for_solution

        s = engineering.review(db, user, ticket, flow, cmd)
        if cmd.decision == "approve":
            complete_sales_assessment_for_solution(db, s, user)
    elif action == "quote":
        commerce.create_quote(db, user, ticket, flow, cmd)
    elif action in ("quote-submit", "contract-submit"):
        commerce.submit(
            db, user, ticket, flow, "QUOTE" if action == "quote-submit" else "CONTRACT"
        )
    elif action == "decision":
        commerce.decision(db, user, ticket, flow, cmd)
    elif action == "contract":
        commerce.create_contract(db, user, ticket, flow, cmd, _contract_from_quote)
    elif action == "register-signature":
        commerce.register_signature(db, user, ticket, flow, cmd)
    elif action == "handover":
        from app.api.v1.endpoints.sales.utils.gate_validation import (
            validate_g4_contract_to_project,
        )

        delivery.handover(db, user, ticket, flow, cmd, validate_g4_contract_to_project)
    elif action == "feedback":
        _modules(db, user, "project", "acceptance", "cost-finance", "performance-hr")
        delivery.publish(db, user, ticket, flow, cmd)
    elif action == "withdraw":
        commerce.withdraw(db, user, flow, cmd)
    elif action == "reopen":
        if flow.status in ("QUOTE_REVIEW", "CONTRACT_REVIEW", "QUOTED"):
            commerce.reopen(db, user, flow)
        else:
            engineering.reopen(db, user, ticket, flow, cmd)
    else:
        raise ValueError("不支持的流程操作")


@router.post("/{ticket_id}/actions")
def perform(
    ticket_id: int,
    cmd: commands.Action,
    db: Session = Database,
    current_user: User = Current,
):
    return workflow.execute(
        db, current_user, ticket_id, cmd, workflow.digest(cmd), _apply
    )
