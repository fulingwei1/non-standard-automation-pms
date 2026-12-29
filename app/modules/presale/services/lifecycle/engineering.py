"""需求、技术草案与独立工程评审。"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func

from app.models.project import Customer
from app.modules.presale.models.core import PresaleSolution, PresaleSolutionCost
from app.modules.presale.models.lifecycle import PresaleSource
from app.modules.presale.models.presale_ai_requirement_analysis import (
    PresaleAIRequirementAnalysis,
)
from app.modules.presale.services import costed_quote, requirement_analysis_bridge
from app.modules.presale.services.project_library import tenant
from .access import demand, opportunity_for
from .planning import margin_policy, propose, verify_modules
from .requirements import FIELDS, confirmed_values
from .state import PresaleFlowMachine

HOUR_UNITS = {"小时", "工时", "h", "H"}


def move(db, flow, state):
    machine = PresaleFlowMachine(flow, db)
    ok, reason = machine.can_transition_to(state)
    if not ok:
        raise ValueError(reason)
    machine.transition_to(state)


def expect(flow, *states):
    if flow.status not in states:
        raise HTTPException(409, f"当前流程状态为 {flow.status}，请刷新后按顺序处理")


def store_intake(db, user, ticket, flow, cmd, sources, analysis):
    expect(flow, "NEW", "ANALYZED")
    records = []
    for source in sources:
        if source.stored_id is not None:
            records.append(dict(id=source.stored_id, **source.metadata()))
            continue
        item = PresaleSource(
            tenant_id=user.tenant_id,
            flow_id=flow.id,
            revision=flow.revision,
            name=source.name,
            kind=source.kind,
            size=len(source.raw),
            uploader_id=user.id,
            content=source.raw,
            parsed=source.pieces,
        )
        db.add(item)
        db.flush()
        records.append(dict(id=item.id, **source.metadata()))
    raw = cmd.inquiry or "；".join(s.name for s in sources)
    record = PresaleAIRequirementAnalysis(
        tenant_id=user.tenant_id,
        presale_ticket_id=ticket.id,
        raw_requirement=raw,
        structured_requirement={"source": "presale_flow", "flow_id": flow.id},
        clarification_questions=analysis["questions"],
        ai_analysis_version="evidence-1",
        ai_model_used=analysis["model"]
        if analysis["engine"] == "local"
        else "local-rules-ocr",
        status="draft",
        created_by=user.id,
    )
    db.add(record)
    db.flush()
    flow.analysis_id = record.id
    flow.data = {
        "inquiry": cmd.inquiry,
        "sources": records,
        "analysis": analysis,
        "opportunity_id": ticket.opportunity_id,
        "customer_id": ticket.customer_id,
    }
    if flow.status == "NEW":
        move(db, flow, "ANALYZED")


def confirm(db, user, ticket, flow, cmd):
    expect(flow, "ANALYZED")
    values = confirmed_values(flow.data["analysis"], cmd.answers)
    analysis = (
        db.query(PresaleAIRequirementAnalysis)
        .filter(
            tenant(PresaleAIRequirementAnalysis, user),
            PresaleAIRequirementAnalysis.id == flow.analysis_id,
            PresaleAIRequirementAnalysis.presale_ticket_id == ticket.id,
        )
        .one_or_none()
    )
    if not analysis:
        raise ValueError("原需求分析已失效")
    analysis.structured_requirement = {
        "project_type": values["equipment"],
        "core_objectives": [values["product"]],
        "functional_requirements": [values["process"]],
        "constraints": [values["site"], values["safety"]],
        "flow_id": flow.id,
    }
    tech = {
        **values,
        "product_object": values["product"],
        "interface_desc": values["interface"],
    }
    ct = re.search(r"(?<![\d.])(\d+)\s*(?:秒|s)(?![a-z])", values["cycle"], re.I)
    if ct:
        tech["ct_seconds"] = int(ct[1])
    analysis.technical_parameters = tech
    analysis.process_flow = {"description": values["process"]}
    analysis.acceptance_criteria = [values["acceptance"]]
    analysis.status = "approved"
    analysis.is_refined = True
    analysis.refinement_count = (analysis.refinement_count or 0) + 1
    db.flush()
    flow.data["confirmed"] = values
    flow.data["confirmation"] = dict(
        note=cmd.confirmation, operator=user.id, at=datetime.now().isoformat()
    )
    if cmd.backfill:
        opportunity_for(db, user, ticket)
        flow.data["backfill"] = requirement_analysis_bridge.confirm_and_backfill(
            db, analysis.id, user.id
        )
    move(db, flow, "CONFIRMED")


def link_opportunity(db, user, ticket, flow, cmd):
    """只允许为未绑定商机的询盘首次绑定，不能根据同名客户自动合并。"""
    expect(flow, "CONFIRMED", "COSTED")
    demand(db, user, "quote:create", "opportunity:read")
    if (
        ticket.opportunity_id
        or ticket.project_id
        or flow.solution_id
        or not cmd.verified
    ):
        raise ValueError("只允许在工程评审前首次关联，请核实商机与客户主体")
    original_customer = ticket.customer_name
    ticket.opportunity_id = cmd.opportunity_id
    opportunity = opportunity_for(db, user, ticket)
    if opportunity.customer_id != cmd.customer_id:
        raise ValueError("商机客户已变化，请重新核对")
    customer = (
        db.query(Customer)
        .filter(tenant(Customer, user), Customer.id == cmd.customer_id)
        .one()
    )
    if ticket.lead_id and opportunity.lead_id and ticket.lead_id != opportunity.lead_id:
        raise ValueError("该商机来自不同线索，不能直接关联")
    ticket.customer_id = customer.id
    ticket.customer_name = customer.customer_name
    ticket.lead_id = ticket.lead_id or opportunity.lead_id
    flow.data.update(
        customer_id=customer.id,
        opportunity_id=opportunity.id,
        linked_inquiry_name=original_customer,
    )
    if flow.status == "COSTED":
        estimate = flow.data["estimate"]
        prior = dict(
            estimate["pricing"], customer_id=customer.id, opportunity_id=opportunity.id
        )
        db.flush()
        request = costed_quote.CostRequest.model_validate(estimate["request"])
        if costed_quote.calculate(db, user, request) != prior:
            raise ValueError("原核价依据已变化，请先重新核价")
        estimate["pricing"] = prior


def plan(db, user, ticket, flow, cmd):
    expect(flow, "CONFIRMED")
    demand(
        db,
        user,
        "knowledge:read",
        "project:read",
        "cost:read",
        "acceptance:read",
        "quote:create",
    )
    flow.data["plan"] = propose(
        db,
        user,
        flow.data["confirmed"],
        cmd.project_id,
        cmd.module_ids,
        cmd.effort_factor,
        ticket.project_id,
    )
    move(db, flow, "PLANNED")


def cost_request(ticket_id, cmd):
    return costed_quote.CostRequest(
        ticket_id=ticket_id,
        margin_pct=cmd.margin_pct,
        tax_pct=cmd.tax_pct,
        tier=cmd.tier,
        line_model=cmd.line_model,
        items=[
            costed_quote.CostLine.model_validate(
                i.model_dump(exclude={"origin", "kind"})
            )
            for i in cmd.items
        ],
    )


def cost(db, user, ticket, flow, cmd, preview=False):
    # COSTED 下允许对各档独立再核价，不破坏已保存的其他档位。
    expect(flow, "PLANNED", "COSTED")
    demand(db, user, "quote:create", "cost:read")
    plan = flow.data["plan"]
    verify_modules(db, user, plan)
    source_rows = plan["materials"] + plan["labor"]
    kinds = []
    seen = set()
    hours = Decimal(0)
    for row in cmd.items:
        if row.origin is not None:
            if row.origin >= len(source_rows) or row.origin in seen:
                raise ValueError("来源行无效或重复，请刷新方案")
            seen.add(row.origin)
            original = source_rows[row.origin]
            expected_kind = (
                "material" if row.origin < len(plan["materials"]) else "labor"
            )
            if expected_kind != row.kind or row.bom_item_id != original.get(
                "bom_item_id"
            ):
                raise ValueError("不可变更原始物料或工时的来源标识")
        elif row.bom_item_id:
            raise ValueError("新增项必须通过选用模块引用 BOM")
        if row.kind == "material" and row.quantity >= Decimal("1000000"):
            raise ValueError("单项物料数量必须小于一百万，超出交接 BOM 的存储范围")
        if row.loss_rate and row.kind != "material":
            raise ValueError("工时和服务不能计入材料损耗")
        if row.kind == "labor":
            if row.unit not in HOUR_UNITS:
                raise ValueError("人工成本必须按小时核算")
            hours += row.quantity
        kinds.append(row.kind)
    if not hours or "material" not in kinds:
        raise ValueError("初步方案至少应保留一项物料和一项人工")
    omitted = {str(n) for n in range(len(source_rows)) if n not in seen}
    if set(cmd.excluded) != omitted:
        raise ValueError("每项未采用的建议行都必须说明原因")
    request = cost_request(ticket.id, cmd)
    pricing = costed_quote.calculate(db, user, request)
    kinds += ["service"] * (len(pricing["items"]) - len(kinds))
    if request.line_model:
        model = pricing["line_model"]
        if (
            not preview
            and request.line_model.use_history
            and not request.line_model.history_token
        ):
            raise ValueError("请先试算并确认历史数据版本")
        hours += Decimal(model["phase_hours"])
        if any(
            p.calendar_days > cmd.lead_days
            for p in request.line_model.phases
            if p.stage != "SUPPORT"
        ):
            raise ValueError("单个交付阶段超过承诺交期，请核实")
    result = dict(
        pricing=pricing,
        kinds=kinds,
        overview=cmd.overview,
        lead_days=cmd.lead_days,
        excluded=cmd.excluded,
        estimated_hours=str(hours),
        margin_policy=margin_policy(
            (Decimal(pricing["subtotal"]) - Decimal(pricing["cost_total"]))
            * 100
            / Decimal(pricing["subtotal"])
        ),
        request=request.model_dump(mode="json"),
        rows=[r.model_dump(mode="json") for r in cmd.items],
    )
    if not preview:
        from . import config_tiers

        flow.data["estimate"] = result
        if config_tiers.table_ready(db):
            config_tiers.upsert_from_cost(db, user, flow, cmd, result)
        if flow.status == "PLANNED":
            move(db, flow, "COSTED")
    return result


def recheck_price(db, user, ticket, flow):
    verify_modules(db, user, flow.data["plan"])
    request = costed_quote.CostRequest.model_validate(flow.data["estimate"]["request"])
    if (
        request.ticket_id != ticket.id
        or costed_quote.calculate(db, user, request) != flow.data["estimate"]["pricing"]
    ):
        raise ValueError("核价依据或工单对应关系已变，请退回重新核价")
    return request


def submit_engineering(db, user, ticket, flow):
    expect(flow, "COSTED")
    demand(db, user, "quote:create", "cost:read")
    opportunity_for(db, user, ticket)
    from . import config_tiers

    if config_tiers.table_ready(db):
        config_tiers.ensure_legacy_tier(db, flow)
        rows = config_tiers.list_rows(db, flow)
        if len(rows) > 1:
            selected = flow.selected_tier or next(
                (r.tier_code for r in rows if r.is_selected), None
            )
            if not selected:
                raise ValueError("多档方案请先选定最终签约档位，再提交工程评审")
            target = next((r for r in rows if r.tier_code == selected), None)
            if not target:
                raise ValueError("选定档位已失效，请重新选定")
            config_tiers.sync_active_estimate(flow, target)
    recheck_price(db, user, ticket, flow)
    estimate = flow.data["estimate"]
    pricing = estimate["pricing"]
    if (
        margin_policy(
            (Decimal(pricing["subtotal"]) - Decimal(pricing["cost_total"]))
            * 100
            / Decimal(pricing["subtotal"])
        )["level"]
        == "below"
    ):
        raise ValueError("低于当前系统报价转合同毛利率下限，请退回重新核价")
    version = (
        db.query(func.count(PresaleSolution.id))
        .filter(tenant(PresaleSolution, user), PresaleSolution.ticket_id == ticket.id)
        .scalar()
        or 0
    ) + 1
    values = flow.data["confirmed"]
    solution = PresaleSolution(
        tenant_id=user.tenant_id,
        solution_no="PSF-" + uuid4().hex,
        ticket_id=ticket.id,
        opportunity_id=ticket.opportunity_id,
        customer_id=ticket.customer_id,
        name=f"{ticket.title[:166]} · 方案 V{version}",
        version=f"V{version}",
        parent_id=flow.solution_id,
        requirement_summary=flow.data["inquiry"] or values["product"],
        test_type=values["equipment"][:100],
        solution_overview=estimate["overview"],
        technical_spec="\n".join(f"{FIELDS[k][0]}：{v}" for k, v in values.items()),
        estimated_cost=Decimal(pricing["cost_total"]),
        suggested_price=Decimal(pricing["subtotal"]),
        estimated_hours=int(
            Decimal(estimate["estimated_hours"]).to_integral_value(
                rounding=ROUND_CEILING
            )
        ),
        estimated_duration=estimate["lead_days"],
        author_id=user.id,
        author_name=user.real_name or user.username,
        review_status="PENDING",
        status="REVIEW",
    )
    db.add(solution)
    db.flush()
    estimate_rows = estimate.get("rows") or []
    for n, line in enumerate(pricing["items"]):
        station = (line.get("evidence") or {}).get("station_group") or ""
        if not station and n < len(estimate_rows):
            station = estimate_rows[n].get("station_group") or ""
        db.add(
            PresaleSolutionCost(
                tenant_id=user.tenant_id,
                solution_id=solution.id,
                category=line["category"],
                item_name=line["name"],
                specification=line["description"][:200],
                unit=line["unit"],
                quantity=Decimal(line["quantity"]),
                unit_price=Decimal(line["unit_cost"]),
                amount=Decimal(line["cost_total"]),
                remark=line["evidence"]["reference"][:500],
                station_group=(station or None),
                sort_order=n + 1,
            )
        )
    flow.solution_id = solution.id
    flow.data["submitted_by"] = user.id
    flow.data["solution"] = {
        "id": solution.id,
        "number": solution.solution_no,
        "version": solution.version,
    }
    flow.data.pop("review", None)
    move(db, flow, "REVIEW")


def solution_for(db, flow, *, approved=False):
    row = (
        db.query(PresaleSolution)
        .filter(
            PresaleSolution.id == flow.solution_id,
            PresaleSolution.tenant_id == flow.tenant_id,
            PresaleSolution.ticket_id == flow.ticket_id,
        )
        .first()
    )
    if (
        not row
        or row.solution_overview != flow.data["estimate"]["overview"]
        or row.version != flow.data["solution"]["version"]
        or row.solution_no != flow.data["solution"]["number"]
        or row.author_id != flow.owner_id
        or row.opportunity_id != flow.data["opportunity_id"]
        or row.customer_id != flow.data["customer_id"]
        or row.estimated_duration != flow.data["estimate"]["lead_days"]
        or row.estimated_cost != Decimal(flow.data["estimate"]["pricing"]["cost_total"])
        or row.suggested_price != Decimal(flow.data["estimate"]["pricing"]["subtotal"])
        or row.technical_spec
        != "\n".join(f"{FIELDS[k][0]}：{v}" for k, v in flow.data["confirmed"].items())
    ):
        raise ValueError("方案内容或版本有变化，请退回重新评审")
    if approved and (
        row.review_status != "APPROVED"
        or row.reviewer_id != flow.data["review"]["user_id"]
    ):
        raise ValueError("方案审核记录不匹配")
    return row


def review(db, user, ticket, flow, cmd):
    expect(flow, "REVIEW")
    demand(db, user, "presale:manage")
    if user.id in (flow.owner_id, flow.data["submitted_by"]):
        raise HTTPException(403, "方案提交人不得自审")
    solution = solution_for(db, flow)
    if solution.review_status != "PENDING":
        raise ValueError("方案状态已变化，请核对原单")
    approved = cmd.decision == "approve"
    if approved and (
        not cmd.verified
        or len(cmd.dispositions) != len(flow.data["plan"]["risks"])
        or any(len(s.strip()) < 2 for s in cmd.dispositions)
    ):
        raise ValueError("请逐项填写风险处置并确认技术条件、BOM 与工时")
    solution.reviewer_id = user.id
    solution.review_time = datetime.now()
    solution.review_comment = cmd.comment
    solution.status = solution.review_status = "APPROVED" if approved else "REJECTED"
    flow.data["review"] = {
        "decision": cmd.decision,
        "user_id": user.id,
        "name": user.real_name or user.username,
        "comment": cmd.comment,
        "at": solution.review_time.isoformat(),
        "dispositions": cmd.dispositions,
    }
    move(db, flow, "ENGINEERED" if approved else "PLANNED")
    return solution


def reopen(db, user, ticket, flow, cmd):
    demand(db, user, "quote:create")
    if flow.status not in ("CONFIRMED",):
        demand(db, user, "cost:read")
    expect(flow, "COSTED", "ENGINEERED", "PLANNED", "CONFIRMED")
    if flow.status in ("COSTED", "ENGINEERED"):
        move(db, flow, "PLANNED")
    elif flow.status == "PLANNED":
        for key in ("plan", "estimate", "review", "submitted_by", "active_tier", "selected_tier"):
            flow.data.pop(key, None)
        flow.selected_tier = None
        from . import config_tiers

        if config_tiers.table_ready(db):
            for row in config_tiers.list_rows(db, flow):
                row.is_active = False
        move(db, flow, "CONFIRMED")
    else:
        for key in ("confirmed", "confirmation", "backfill"):
            flow.data.pop(key, None)
        move(db, flow, "ANALYZED")
