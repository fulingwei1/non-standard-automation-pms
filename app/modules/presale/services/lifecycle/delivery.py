"""明确签约事实后才交接项目，按原始变更记录生成可复核的知识回填。"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func

from app.core.sales_permissions import check_sales_data_permission
from app.models.acceptance import AcceptanceIssue, AcceptanceOrder
from app.models.material import BomHeader, BomItem
from app.models.project import ProjectCost
from app.models.project.document import ProjectDocument
from app.models.sales.contracts import ContractDeliverable
from app.models.sales.operation_log import SalesOperationType
from app.models.timesheet import Timesheet
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from app.modules.presale.services.project_library import tenant, require_project
from app.services.cost.cost_basis import actual_project_cost_filter
from app.services.sales.contract.status_service import normalize_contract_status
from app.services.sales.contract_operation_audit import (
    contract_audit_value,
    log_contract_operation,
)
from app.services.sales.payment_plan_service import PaymentPlanService
from app.services.status_handlers.contract_handler import ContractStatusHandler
from .access import demand, operator
from .commerce import approval, contract_for
from .engineering import expect, move, solution_for
from .requirements import FIELDS

logger = logging.getLogger(__name__)


def _draft_bom(db, project, flow, user):
    estimate = flow.data["estimate"]
    lines = [
        line
        for line, k in zip(estimate["pricing"]["items"], estimate["kinds"])
        if k == "material"
    ]
    bom = BomHeader(
        tenant_id=flow.tenant_id,
        bom_no=f"PRE-{project.project_code}-{flow.id}",
        bom_name=f"{project.project_name[:130]} · 售前移交",
        project_id=project.id,
        version="1.0",
        is_latest=False,
        status="DRAFT",
        total_items=len(lines),
        created_by=user.id,
        total_amount=sum(Decimal(r["cost_total"]) for r in lines),
        remark="售前审核基线，仅供设计核查。需正式选型、审核和发布后方可采购。",
    )
    db.add(bom)
    db.flush()
    for index, line in enumerate(lines, 1):
        proof = line["evidence"]
        original = None
        if proof.get("bom_item_id"):
            original = (
                db.query(BomItem)
                .filter(BomItem.id == proof["bom_item_id"], tenant(BomItem, user))
                .first()
            )
        db.add(
            BomItem(
                tenant_id=flow.tenant_id,
                bom_id=bom.id,
                item_no=index,
                material_id=original.material_id
                if original and original.material_code == proof.get("material_code")
                else None,
                material_code=proof.get("material_code")
                or f"PRE-{flow.id}-{index:03d}",
                material_name=line["name"],
                specification=line.get("description"),
                unit=line["unit"],
                quantity=Decimal(line["quantity"]),
                unit_price=Decimal(line["unit_cost"]),
                amount=Decimal(line["cost_total"]),
                source_type=original.source_type if original else "TBD",
                remark=f"待工程确认 · {proof['reference'][:300]}",
            )
        )
    return bom


def handover(db, user, ticket, flow, cmd, check_gate):
    expect(flow, "SIGNED")
    demand(db, user, "contract:create", "project:create", "cost:read")
    from . import config_tiers

    config_tiers.require_selected_for_handover(flow, db)
    if config_tiers.table_ready(db) and flow.selected_tier:
        row = config_tiers.get_row(db, flow, flow.selected_tier)
        if row:
            config_tiers.sync_active_estimate(flow, row)
    approval(db, flow, "QUOTE", passed=True)
    approval(db, flow, "CONTRACT", passed=True)
    solution = solution_for(db, flow, approved=True)
    contract = contract_for(db, flow)
    if not check_sales_data_permission(contract, user, db, "sales_owner_id"):
        raise HTTPException(403, "无权对该合同建项")
    if (
        normalize_contract_status(contract.status) != "SIGNED"
        or not contract.signing_date
        or contract.signing_date.isoformat() != flow.data["signature"]["date"]
        or contract.customer_contract_no != flow.data["signature"]["customer_reference"]
    ):
        raise ValueError("合同签署记录已变化，请核对原件")
    if contract.project_id or ticket.project_id or solution.project_id:
        raise ValueError("原合同、工单或方案已关联项目，不重复建项")
    if cmd.delivery_date < contract.signing_date:
        raise ValueError("计划交付日期不能早于合同签署日期")
    manager = operator(db, user, cmd.manager_id)
    deliverables = (
        db.query(ContractDeliverable)
        .filter(
            ContractDeliverable.contract_id == contract.id,
            tenant(ContractDeliverable, user),
        )
        .all()
    )
    valid, errors = check_gate(contract, deliverables)
    if not valid:
        raise ValueError("项目交接条件未满足：" + "；".join(errors))
    before = contract_audit_value(contract)
    project = ContractStatusHandler(db).handle_contract_signed(
        contract.id, auto_create_project=True
    )
    if (
        not project
        or project.contract_id != contract.id
        or ticket.project_id != project.id
        or solution.project_id != project.id
    ):
        raise ValueError("原合同、项目与售前方案未形成一致关联")
    if project.tenant_id not in (None, user.tenant_id):
        raise ValueError("项目租户不一致")
    project.tenant_id = user.tenant_id
    project.project_name = cmd.name
    project.pm_id = manager.id
    if ticket.pm_user_id is None:
        ticket.pm_user_id = manager.id
    project.pm_name = manager.real_name or manager.username
    project.planned_end_date = cmd.delivery_date
    project.requirements = "\n".join(
        f"{FIELDS[k][0]}：{v}" for k, v in flow.data["confirmed"].items()
    )
    project.description = cmd.instructions
    project.product_category = flow.data["confirmed"]["equipment"][:50]
    project.created_by = user.id
    flow.project_id = project.id
    bom = _draft_bom(db, project, flow, user)
    # 冻结售前估算分项快照，并生成可立项调整的 INITIAL 分项预算草稿
    from app.services.presale_budget_baseline import seed_from_handover

    baseline = seed_from_handover(db, project=project, flow=flow, user=user)
    db.flush()
    plans = []
    payments = PaymentPlanService(db)
    if payments._parse_payment_terms_configurations(contract.payment_terms):
        plans = payments.generate_payment_plans_from_contract(contract)
        for plan in plans:
            if plan.tenant_id not in (None, user.tenant_id):
                raise ValueError("收款计划公司与合同不一致")
            plan.tenant_id = user.tenant_id
        # 每一期按分取整，合同尾差并入末期，禁止空计划被当成已收款。
        if plans:
            plans[-1].planned_amount = contract.total_amount - sum(
                Decimal(str(row.planned_amount)).quantize(Decimal(".01"))
                for row in plans[:-1]
            )
            if plans[-1].planned_amount <= 0:
                raise ValueError("收款计划尾期金额不合法")
    snapshot = baseline.get("snapshot")
    seeded_budget = baseline.get("budget")
    pack = dict(
        project_id=project.id,
        project_code=project.project_code,
        name=cmd.name,
        manager_id=manager.id,
        manager=project.pm_name,
        delivery_date=cmd.delivery_date.isoformat(),
        instructions=cmd.instructions,
        bom_id=bom.id,
        bom_no=bom.bom_no,
        bom_status="DRAFT",
        payment_count=len(plans),
        handed_by=user.id,
        handed_at=datetime.now().isoformat(),
        presale_snapshot_id=snapshot.id if snapshot else None,
        initiation_budget_id=seeded_budget.id if seeded_budget else None,
        budget_baseline_created=bool(baseline.get("created")),
    )
    try:
        from app.services.standard_module.configurator_service import PresaleConfiguratorService

        tid = user.tenant_id
        if tid and flow.id:
            cfg = PresaleConfiguratorService(db, int(tid))
            if cfg.has_active_baseline(flow.id):
                cfg.apply_baseline_to_project(flow.id, project.id, user.id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("售前选型基线带入项目失败（交接已继续）: %s", exc, exc_info=True)
    flow.data["handover"] = pack
    db.add(
        ProjectDocument(
            project_id=project.id,
            tenant_id=user.tenant_id,
            doc_type="PRESALE_HANDOVER",
            doc_name="签约与工程交接包",
            file_path=f"/api/v1/presale/flows/{ticket.id}/handover",
            file_type="json",
            file_name=f"{project.project_code}-handover.json",
            uploaded_by=user.id,
            status="APPROVED",
            description="只读快照，含技术条件、工程审核、风险、交付物及成本基线",
        )
    )
    log_contract_operation(
        db,
        contract,
        SalesOperationType.UPDATE,
        user,
        old_value=before,
        new_value=contract_audit_value(contract),
        operation_desc="交接项目并生成待确认 BOM",
    )
    move(db, flow, "HANDED_OVER")


def pack_for(flow):
    data = flow.data
    return dict(
        ticket_id=flow.ticket_id,
        project_id=flow.project_id,
        analysis_id=flow.analysis_id,
        solution_id=flow.solution_id,
        quote_id=flow.quote_id,
        quote_version_id=flow.quote_version_id,
        contract_id=flow.contract_id,
        quote_approval_id=flow.quote_approval_id,
        contract_approval_id=flow.contract_approval_id,
        sources=data["sources"],
        confirmed=data["confirmed"],
        confirmation=data["confirmation"],
        modules=data["plan"]["modules"],
        risks=data["plan"]["risks"],
        review=data["review"],
        solution=data["estimate"]["overview"],
        estimated_hours=data["estimate"]["estimated_hours"],
        items=data["estimate"]["rows"],
        pricing=data["estimate"]["pricing"],
        contract=data["contract"],
        sales=data["sales"],
        signature=data["signature"],
        handover=data["handover"],
    )


def feedback_basis(db, user, flow):
    expect(flow, "HANDED_OVER", "CLOSED")
    demand(
        db,
        user,
        "knowledge:read",
        "project:read",
        "cost:read",
        "acceptance:read",
        "timesheet:read",
    )
    project = require_project(db, user, flow.project_id)
    if project.contract_id != flow.contract_id:
        raise ValueError("项目与原合同的关联已经变化")
    costs = (
        db.query(ProjectCost)
        .filter(
            tenant(ProjectCost, user),
            ProjectCost.project_id == project.id,
            actual_project_cost_filter(),
        )
        .order_by(ProjectCost.id)
        .all()
    )
    by_type = {}
    for line in costs:
        label = line.cost_type or line.cost_category or "未分类"
        by_type[label] = by_type.get(label, Decimal(0)) + line.amount
    hours = (
        db.query(func.sum(Timesheet.hours))
        .filter(
            tenant(Timesheet, user),
            Timesheet.project_id == project.id,
            Timesheet.rd_project_id.is_(None),
            Timesheet.status == "APPROVED",
        )
        .scalar()
    )
    orders = (
        db.query(AcceptanceOrder)
        .filter(tenant(AcceptanceOrder, user), AcceptanceOrder.project_id == project.id)
        .order_by(AcceptanceOrder.id)
        .all()
    )
    finals = [
        o
        for o in orders
        if o.acceptance_type == "FINAL" and o.status not in ("CANCELLED", "VOID")
    ]
    final = finals[-1] if finals else None
    issues = (
        db.query(AcceptanceIssue)
        .filter(
            tenant(AcceptanceIssue, user),
            AcceptanceIssue.order_id.in_([o.id for o in orders]),
        )
        .order_by(AcceptanceIssue.id)
        .all()
    )
    problems = []
    if project.stage != "S9":
        problems.append("项目尚未进入质保结项阶段")
    if not final or final.status != "COMPLETED" or final.overall_result != "PASSED":
        problems.append("未取得最新终验通过记录")
    if any(i.is_blocking and i.status != "CLOSED" for i in issues):
        problems.append("存在未关闭的阻塞问题")
    actual = sum(by_type.values(), Decimal(0))
    if not costs or actual <= 0:
        problems.append("缺少有效的实际成本明细")
    quoted = Decimal(flow.data["estimate"]["pricing"]["cost_total"])
    revenue = Decimal(flow.data["estimate"]["pricing"]["subtotal"])
    result = dict(
        project_code=project.project_code,
        project_id=project.id,
        stage=project.stage,
        actual_total_cost=str(actual) if costs else None,
        quote_cost=str(quoted),
        actual_margin=str(((revenue - actual) * 100 / revenue).quantize(Decimal(".01")))
        if costs
        else None,
        cost_deviation=str(actual - quoted) if costs else None,
        approved_hours=str(hours) if hours is not None else None,
        estimated_hours=flow.data["estimate"]["estimated_hours"],
        cost_rows=len(costs),
        breakdown={k: str(v) for k, v in by_type.items()},
        problems=problems,
        final_order=final.order_no if final else None,
        orders=[
            dict(
                id=o.id,
                no=o.order_no,
                kind=o.acceptance_type,
                status=o.status,
                result=o.overall_result,
                conclusion=o.conclusion,
            )
            for o in orders
        ],
        issues=[
            dict(
                id=i.id,
                no=i.issue_no,
                title=i.title,
                status=i.status,
                solution=i.solution,
            )
            for i in issues
        ],
    )
    # 原单金额、验收状态或经验发生变化后，旧页面需要重新复核。
    evidence = [
        result,
        [(r.id, str(r.amount), str(r.cost_date), r.source_no) for r in costs],
    ]
    result["basis"] = hashlib.sha256(
        json.dumps(evidence, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    prior = flow.data.get("feedback")
    result["changed"] = bool(prior and prior["basis"] != result["basis"])
    return result


def publish(db, user, ticket, flow, cmd):
    demand(db, user, "knowledge:write")
    current = feedback_basis(db, user, flow)
    if not cmd.verified:
        raise ValueError("请先核对成本明细和验收经验")
    if current["basis"] != cmd.basis:
        raise ValueError("实际数据已变化，请刷新复盘依据")
    if current["problems"]:
        raise ValueError("；".join(current["problems"]))
    if (
        flow.status == "CLOSED"
        and not current["changed"]
        and flow.data["feedback"]["findings"] == cmd.findings
    ):
        raise ValueError("本次实际数据与经验已入库")
    if flow.case_id:
        case = (
            db.query(PresaleKnowledgeCase)
            .filter(
                tenant(PresaleKnowledgeCase, user),
                PresaleKnowledgeCase.id == flow.case_id,
                PresaleKnowledgeCase.source_project_id == flow.project_id,
                PresaleKnowledgeCase.is_public.is_(False),
            )
            .first()
        )
        if not case:
            raise ValueError("原知识记录不存在或已变更，请先核对")
    else:
        case = PresaleKnowledgeCase(
            tenant_id=user.tenant_id, source_project_id=flow.project_id, is_public=False
        )
        db.add(case)
    confirmed = flow.data["confirmed"]
    case.case_name = (current["project_code"] + " · " + flow.data["handover"]["name"])[
        :200
    ]
    case.equipment_type = confirmed["equipment"][:100]
    case.project_summary = flow.data["estimate"]["overview"]
    case.technical_highlights = (
        confirmed["process"] + "；" + confirmed["cycle"] + "；" + confirmed["accuracy"]
    )
    case.lessons_learned = "\n".join(
        [cmd.findings]
        + [
            f"{i['no']} {i['title']}：{i['solution'] or '未记录处置'}"
            for i in current["issues"]
        ]
    )
    case.tags = ["售前复盘", confirmed["equipment"][:50], current["project_code"]]
    db.flush()
    flow.case_id = case.id
    flow.data["feedback"] = {
        **current,
        "changed": False,
        "findings": cmd.findings,
        "by": user.id,
        "at": datetime.now().isoformat(),
        "case_id": case.id,
    }
    if flow.status != "CLOSED":
        move(db, flow, "CLOSED")
