"""复用报价、合同、统一审批服务，以审定版本和原始金额校验下游动作。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_

from app.core.sales_permissions import check_sales_data_permission
from app.models.approval import ApprovalInstance, ApprovalTask, ApprovalTemplate
from app.models.sales.contracts import Contract
from app.models.sales.operation_log import SalesOperationType
from app.models.sales.quotes import Quote, QuoteItem, QuoteVersion
from app.models.user import User
from app.modules.presale.services import costed_quote
from app.modules.presale.services.presale_ai_quotation_service import (
    AIQuotationGeneratorService,
)
from app.modules.presale.services.project_library import tenant, allowed
from app.services.approval_engine import ApprovalEngineService
from app.services.contract_approval import ContractApprovalService
from app.services.quote_approval import QuoteApprovalService
from app.services.sales.contract.status_service import (
    apply_contract_status,
    normalize_contract_status,
)
from app.services.sales.contract_operation_audit import (
    contract_audit_value,
    log_contract_operation,
)
from app.services.sales.quote_operation_audit import (
    log_quote_operation,
    quote_audit_value,
)
from .access import demand, opportunity_for, approval_access
from .engineering import expect, move, recheck_price, solution_for
from app.services.sales.margin_alert_service import MarginAlertService


def _low_margin_detail(
    *,
    code: str,
    message: str,
    gross_margin: float,
    policy: dict,
    alert_level: str,
) -> dict:
    return {
        "code": code,
        "message": message,
        "gross_margin": float(gross_margin),
        "level": policy["level"],
        "alert_level": alert_level,
        "thresholds": {
            "minimum": float(policy["minimum"]),
            "warning": float(policy["warning"]),
        },
        "options": ["return_to_pricing", "request_special_approval"],
        "requires_justification": True,
    }


def _require_or_request_margin_gate(
    db,
    user,
    *,
    gross_margin,
    quote_id: int | None = None,
    request_special_approval: bool = False,
    justification: str | None = None,
    allow_create_alert: bool = False,
    pending_code: str = "LOW_MARGIN_SPECIAL_APPROVAL_REQUIRED",
    pending_message: str = (
        "毛利率低于红线，可退回重新核价或提交低毛利特批申请（须填战略/商务理由）"
    ),
):
    """
    毛利红线门禁：绿灯放行；黄/红灯需有效特批或发起特批申请。

    返回 (policy, alert_record_or_None, should_create_alert)。
    """
    service = MarginAlertService(db, tenant_id=getattr(user, "tenant_id", None))
    policy = service.evaluate_policy_level(gross_margin)
    if policy["level"] == "normal":
        return policy, None, False

    if quote_id is not None:
        approved = service.get_valid_approved_alert(quote_id)
        if approved is not None:
            return policy, approved, False

    if allow_create_alert and request_special_approval and justification:
        return policy, None, True

    raise HTTPException(
        status_code=400,
        detail=_low_margin_detail(
            code=pending_code,
            message=pending_message,
            gross_margin=policy["gross_margin"],
            policy=policy,
            alert_level=policy["alert_level"],
        ),
    )


class BoundApprovalEngine(ApprovalEngineService):
    """仅用于贯通单据。无审批人员时禁止引擎自动跳过节点。"""

    def __init__(self, db, flow):
        super().__init__(db)
        self.flow_record = flow
        self.router.sales_tenant_id = flow.tenant_id

    def _create_node_tasks(self, instance, node, context):
        if (
            node.tenant_id != self.flow_record.tenant_id
            or node.flow_id != instance.flow_id
            or instance.flow is None
            or instance.flow.tenant_id != self.flow_record.tenant_id
            or not instance.flow.is_active
            or not node.is_active
        ):
            raise ValueError("审批节点未配置本公司归属，无法生成有效待办")
        approvers = set(self.router.resolve_approvers(node, context))
        if not approvers:
            raise ValueError("审批节点没有可用审批人，请检查审批模板")
        active = {
            uid
            for (uid,) in self.db.query(User.id).filter(
                User.id.in_(approvers),
                User.tenant_id == self.flow_record.tenant_id,
                User.is_active.is_(True),
            )
        }
        if active != approvers or active == {instance.initiator_id}:
            raise ValueError("审批人无效，或仅有提交人本人，请核对审批配置")
        if instance.initiator_id in active:
            raise ValueError("节点包含发起人本人，请先核对独立审批人配置")
        for person in self.db.query(User).filter(User.id.in_(approvers)):
            if not approval_access(self.db, person, instance.entity_type):
                raise ValueError(
                    f"审批节点「{node.node_name}」缺少单据读取或审批权限，请核对配置"
                )
        if instance.tenant_id is None:
            instance.tenant_id = self.flow_record.tenant_id
        super()._create_node_tasks(instance, node, context)
        self.db.flush()
        tasks = (
            self.db.query(ApprovalTask)
            .filter(
                ApprovalTask.instance_id == instance.id,
                ApprovalTask.node_id == node.id,
                ApprovalTask.status.in_(("PENDING", "WAITING")),
            )
            .all()
        )
        if not tasks or all(t.assignee_id == instance.initiator_id for t in tasks):
            raise ValueError("未生成独立审批人的待办，已撤销本次操作")
        for t in tasks:
            if t.tenant_id is None:
                t.tenant_id = self.flow_record.tenant_id
            person = self.db.get(User, t.assignee_id)
            if (
                t.tenant_id != self.flow_record.tenant_id
                or not person
                or not person.is_active
                or person.tenant_id != t.tenant_id
                or person.id == instance.initiator_id
                or not approval_access(self.db, person, instance.entity_type)
            ):
                raise ValueError("审批人归属异常，不能提交")


def quote_pair(db, flow):
    q = (
        db.query(Quote)
        .filter(Quote.id == flow.quote_id, Quote.tenant_id == flow.tenant_id)
        .first()
    )
    v = (
        db.query(QuoteVersion)
        .filter(
            QuoteVersion.id == flow.quote_version_id,
            QuoteVersion.tenant_id == flow.tenant_id,
            QuoteVersion.quote_id == flow.quote_id,
        )
        .first()
    )
    if (
        not q
        or not v
        or q.current_version_id != v.id
        or v.presale_solution_id != flow.solution_id
        or v.presale_ticket_id != flow.ticket_id
    ):
        raise ValueError("报价当前版本与工程审核版本不一致")
    pricing = flow.data["estimate"]["pricing"]
    if (
        q.opportunity_id != pricing["opportunity_id"]
        or q.customer_id != flow.data["sales"]["customer_id"]
    ):
        raise ValueError("报价客户或商机发生变化")
    for key, field in [
        ("subtotal", "amount_without_tax"),
        ("total", "amount_with_tax"),
        ("total", "total_price"),
        ("tax", "tax_amount"),
        ("tax_pct", "tax_rate"),
        ("cost_total", "cost_total"),
        ("gross_margin", "gross_margin"),
    ]:
        if Decimal(pricing[key]) != getattr(v, field):
            raise ValueError("报价金额、税率或毛利已变更，需重新核价")
    if (
        v.lead_time_days != flow.data["estimate"]["lead_days"]
        or v.risk_terms != flow.data["sales"]["risk_terms"]
    ):
        raise ValueError("交期或风险条款已变更，需重新审核")
    items = (
        db.query(QuoteItem)
        .filter(
            QuoteItem.quote_version_id == v.id, QuoteItem.tenant_id == flow.tenant_id
        )
        .order_by(QuoteItem.id)
        .all()
    )
    if len(items) != len(pricing["items"]) or any(
        (r.item_name, r.unit, r.qty, r.cost, r.unit_price, r.specification or "")
        != (
            b["name"],
            b["unit"],
            Decimal(b["quantity"]),
            Decimal(b["unit_cost"]),
            Decimal(b["unit_price"]),
            b["description"],
        )
        for r, b in zip(items, pricing["items"])
    ):
        raise ValueError("报价明细与审定清单不一致")
    return q, v


def create_quote(db, user, ticket, flow, cmd=None):
    expect(flow, "ENGINEERED")
    demand(db, user, "cost:read", "quote:create")
    opportunity_for(db, user, ticket)
    solution = solution_for(db, flow, approved=True)
    request = recheck_price(db, user, ticket, flow)
    pricing = flow.data["estimate"]["pricing"]
    gross_margin = (
        (Decimal(pricing["subtotal"]) - Decimal(pricing["cost_total"]))
        * 100
        / Decimal(pricing["subtotal"])
    ).quantize(Decimal("0.01"))
    request_special = bool(getattr(cmd, "request_special_approval", False))
    justification = getattr(cmd, "justification", None)
    policy, _approved, should_create_alert = _require_or_request_margin_gate(
        db,
        user,
        gross_margin=gross_margin,
        quote_id=None,
        request_special_approval=request_special,
        justification=justification,
        allow_create_alert=True,
    )
    body = costed_quote.SaveRequest(
        **request.model_dump(), request_id=uuid4(), confirmed=True
    )
    draft = costed_quote.save_draft(db, user, body)
    flow.cost_draft_id = draft["id"]
    quote = AIQuotationGeneratorService(db, tenant_id=flow.tenant_id).promote_to_sales_quote(
        draft["id"], user.id, ticket.opportunity_id
    )
    version = db.get(QuoteVersion, quote.current_version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="报价版本不存在")
    version.presale_solution_id = solution.id
    version.lead_time_days = flow.data["estimate"]["lead_days"]
    version.risk_terms = "\n".join(
        [
            version.risk_terms or "",
            f"工程审核 {solution.solution_no}（{solution.version}）",
            flow.data["review"]["comment"],
            *([flow.data["estimate"]["request"]["line_model"]["scope_note"]] if pricing.get("line_model") else []),
        ]
        + [
            f"{risk} → {resolution}"
            for risk, resolution in zip(
                flow.data["plan"]["risks"], flow.data["review"]["dispositions"]
            )
        ]
    )
    flow.quote_id = quote.id
    flow.quote_version_id = version.id
    flow.data["sales"] = dict(
        number=quote.quote_code,
        customer_id=quote.customer_id,
        version=version.version_no,
        risk_terms=version.risk_terms,
        valid_until=quote.valid_until.isoformat(),
        source=draft["number"],
    )
    if should_create_alert:
        alert_service = MarginAlertService(
            db, tenant_id=getattr(user, "tenant_id", None) or flow.tenant_id
        )
        alert_payload = {
            "quote_id": quote.id,
            "quote_version_id": version.id,
            "total_price": float(version.total_price or 0),
            "total_cost": float(version.cost_total or 0),
            "gross_margin": float(version.gross_margin or policy["gross_margin"]),
            "alert_level": policy["alert_level"],
            "alert_required": True,
            "thresholds": {
                "standard": policy["warning"],
                "warning": policy["minimum"],
                "alert": policy["minimum"],
                "minimum": policy["minimum"],
            },
        }
        alert = alert_service.create_alert_record(
            quote_id=quote.id,
            requested_by=user.id,
            justification=justification,
            quote_version_id=version.id,
            commit=False,
            check_result=alert_payload,
        )
        flow.data["margin_alert"] = dict(
            record_id=alert.id,
            alert_level=alert.alert_level,
            status=alert.status,
            gross_margin=float(alert.gross_margin or policy["gross_margin"]),
            level=policy["level"],
        )
        version.risk_terms = "\n".join(
            filter(
                None,
                [
                    version.risk_terms or "",
                    f"低毛利特批申请 #{alert.id}（{alert.alert_level}）待审批",
                ],
            )
        )
    db.flush()
    log_quote_operation(
        db,
        quote,
        SalesOperationType.CREATE,
        user,
        new_value=quote_audit_value(quote),
        operation_desc="从审定售前方案生成报价",
        remark=solution.solution_no,
    )
    move(db, flow, "QUOTED")


def contract_for(db, flow):
    c = (
        db.query(Contract)
        .filter(Contract.id == flow.contract_id, Contract.tenant_id == flow.tenant_id)
        .first()
    )
    q, v = quote_pair(db, flow)
    if (
        not c
        or c.quote_id != v.id
        or c.opportunity_id != q.opportunity_id
        or c.customer_id != q.customer_id
    ):
        raise ValueError("合同与原报价版本不匹配")
    if any(
        getattr(c, k) != getattr(v, key)
        for k, key in (
            ("total_amount", "total_price"),
            ("amount_without_tax", "amount_without_tax"),
            ("amount_with_tax", "amount_with_tax"),
            ("tax_amount", "tax_amount"),
            ("tax_rate", "tax_rate"),
        )
    ):
        raise ValueError("合同金额与审定报价不一致")
    agreed = flow.data["contract"]
    if (
        c.contract_code,
        c.contract_name,
        c.payment_terms,
        c.delivery_terms,
        c.contract_subject,
    ) != (
        agreed["number"],
        agreed["name"],
        agreed["payment_terms"],
        agreed["delivery_terms"],
        agreed["acceptance"],
    ):
        raise ValueError("合同条款已变更，请重新审核")
    return c


def approval(db, flow, kind, *, passed=False):
    quote = kind == "QUOTE"
    ref = flow.quote_approval_id if quote else flow.contract_approval_id
    eid = flow.quote_id if quote else flow.contract_id
    record = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.id == ref,
            ApprovalInstance.tenant_id == flow.tenant_id,
            ApprovalInstance.entity_type == kind,
            ApprovalInstance.entity_id == eid,
        )
        .first()
    )
    if not record:
        raise ValueError("无法核对原审批实例")
    if passed:
        if (
            record.status != "APPROVED"
            or not record.final_approver_id
            or record.final_approver_id == record.initiator_id
        ):
            raise ValueError("原单尚未完成独立审批")
        proof = (
            db.query(ApprovalTask)
            .filter(
                ApprovalTask.instance_id == record.id,
                ApprovalTask.tenant_id == flow.tenant_id,
                ApprovalTask.assignee_id == record.final_approver_id,
                ApprovalTask.status == "COMPLETED",
                ApprovalTask.action == "APPROVE",
            )
            .first()
        )
        if not proof:
            raise ValueError("缺少最终审批记录")
        if quote:
            q, v = quote_pair(db, flow)
            if (
                q.status not in ("APPROVED", "ACCEPTED")
                or record.form_data.get("version_id") != v.id
            ):
                raise ValueError("对应报价版本未通过审批")
        else:
            c = contract_for(db, flow)
            if normalize_contract_status(c.status) not in (
                "APPROVED",
                "SIGNED",
                "EXECUTING",
                "COMPLETED",
            ):
                raise ValueError("对应合同未通过审批")
    return record


def _engine(db, flow, kind):
    service = (
        QuoteApprovalService(db) if kind == "QUOTE" else ContractApprovalService(db)
    )
    prop = "approval_engine" if kind == "QUOTE" else "engine"
    setattr(service, prop, BoundApprovalEngine(db, flow))
    return service


def submit(db, user, ticket, flow, kind):
    quote = kind == "QUOTE"
    expect(flow, "QUOTED" if quote else "CONTRACT")
    demand(db, user, "quote:create" if quote else "contract:create", "cost:read")
    opportunity_for(db, user, ticket)
    solution_for(db, flow, approved=True)
    q, v = quote_pair(db, flow)
    template_code = "SALES_QUOTE_APPROVAL" if quote else "SALES_CONTRACT_APPROVAL"
    # 使用现有正式模板，未发布或无节点时不可实现“通过”。
    template = (
        db.query(ApprovalTemplate)
        .filter(
            ApprovalTemplate.template_code == template_code,
            or_(
                ApprovalTemplate.tenant_id == flow.tenant_id,
                ApprovalTemplate.tenant_id.is_(None),
            ),
            ApprovalTemplate.is_active.is_(True),
            ApprovalTemplate.is_published.is_(True),
        )
        .first()
    )
    if not template:
        raise ValueError(f"缺少已发布的审批模板 {template_code}")
    service = _engine(db, flow, kind)
    if quote:
        recheck_price(db, user, ticket, flow)
        if not check_sales_data_permission(q, user, db, "owner_id"):
            raise HTTPException(403, "无权提交该报价")
        output = service.submit_quotes_for_approval(
            quote_ids=[q.id],
            initiator_id=user.id,
            version_ids=[v.id],
            comment=f"方案 {flow.solution_id}，核对未税毛利 {v.gross_margin}%",
        )
        results, errors = output["success"], output["errors"]
    else:
        approval(db, flow, "QUOTE", passed=True)
        c = contract_for(db, flow)
        if not check_sales_data_permission(c, user, db, "sales_owner_id"):
            raise HTTPException(403, "无权提交该合同")
        results, errors = service.submit_contracts_for_approval(
            [c.id], user.id, comment="核对合同与审定报价"
        )
    if errors or not results:
        error = errors[0].get("error", "") if errors else ""
        reason = (
            error
            if len(error) < 180 and "SQL" not in error and "SELECT" not in error
            else "请核对模板和审批人配置"
        )
        raise ValueError("未提交审批：" + reason)
    instance = db.get(ApprovalInstance, results[0]["instance_id"])
    if (
        not instance
        or instance.tenant_id != flow.tenant_id
        or instance.template_id != template.id
        or instance.status != "PENDING"
        or not instance.current_node_id
    ):
        raise ValueError("没有生成有效的待审批任务，操作已撤销")
    if quote:
        flow.quote_approval_id = instance.id
        v.approval_instance_id = instance.id
        v.approval_status = "PENDING"
        move(db, flow, "QUOTE_REVIEW")
    else:
        flow.contract_approval_id = instance.id
        move(db, flow, "CONTRACT_REVIEW")


def decision(db, user, ticket, flow, cmd):
    expect(flow, "QUOTE_REVIEW", "CONTRACT_REVIEW")
    quote = flow.status == "QUOTE_REVIEW"
    kind = "QUOTE" if quote else "CONTRACT"
    if not approval_access(db, user, kind):
        raise HTTPException(403, "当前账号没有对应单据的审批资格")
    record = approval(db, flow, kind)
    if record.status != "PENDING":
        raise HTTPException(409, "该审批已结束，请刷新原单")
    task = (
        db.query(ApprovalTask)
        .filter(
            ApprovalTask.id == cmd.task_id,
            tenant(ApprovalTask, user),
            ApprovalTask.instance_id == record.id,
            ApprovalTask.node_id == record.current_node_id,
            ApprovalTask.task_type == "APPROVAL",
            ApprovalTask.assignee_id == user.id,
            ApprovalTask.status == "PENDING",
        )
        .with_for_update()
        .first()
    )
    if not task or user.id in (record.initiator_id, flow.owner_id):
        raise HTTPException(403, "请由当前节点指定的独立审批人操作")
    if (
        task.node is None
        or task.node.tenant_id != flow.tenant_id
        or not task.node.is_active
        or task.node.flow_id != record.flow_id
        or not record.flow
        or record.flow.tenant_id != flow.tenant_id
        or not record.flow.is_active
    ):
        raise ValueError("当前审批节点已失效或归属不一致")
    if cmd.decision == "approve":
        if quote:
            quote_pair(db, flow)
        else:
            contract_for(db, flow)
        solution_for(db, flow, approved=True)
    service = _engine(db, flow, kind)
    if not allowed(db, user, kind.lower() + ":approve"):
        # 统一审批中心的任务仍由原引擎执行，不能据此读取内部成本。
        demand(db, user, "approval:approve", "approval:read", kind.lower() + ":read")
        engine = BoundApprovalEngine(db, flow)
        if cmd.decision == "approve":
            engine.approve(task.id, user.id, comment=cmd.comment)
        else:
            engine.reject(task.id, user.id, comment=cmd.comment)
    elif quote:
        service.perform_action(task.id, cmd.decision, user.id, comment=cmd.comment)
    elif cmd.decision == "approve":
        service.approve_task(task.id, user.id, comment=cmd.comment)
    else:
        service.reject_task(task.id, user.id, comment=cmd.comment)
    db.flush()
    db.refresh(record)
    if quote:
        version = db.get(QuoteVersion, flow.quote_version_id)
        if version is None:
            raise HTTPException(status_code=404, detail="报价版本不存在")
        version.approval_status = record.status
        if record.status == "APPROVED":
            version.approved_by = user.id
            version.approved_at = datetime.now()


def create_contract(db, user, ticket, flow, cmd, create_from_quote):
    expect(flow, "QUOTE_REVIEW", "CONTRACT")
    demand(db, user, "contract:create", "cost:read")
    opportunity_for(db, user, ticket)
    solution_for(db, flow, approved=True)
    approval(db, flow, "QUOTE", passed=True)
    q, v = quote_pair(db, flow)
    _require_or_request_margin_gate(
        db,
        user,
        gross_margin=v.gross_margin,
        quote_id=q.id,
        allow_create_alert=False,
        pending_code="LOW_MARGIN_APPROVAL_PENDING",
        pending_message=(
            "低毛利特批尚未通过，报价不能进入签约环节；请等待审批或退回重新核价"
        ),
    )
    if q.valid_until and q.valid_until < date.today():
        raise ValueError("报价已过期，请重新核对")
    if flow.status == "CONTRACT":
        contract = contract_for(db, flow)
        if normalize_contract_status(contract.status) not in ("DRAFT", "REJECTED"):
            raise ValueError("请先核对合同当前状态")
        old = contract_audit_value(contract)
        contract.contract_name = cmd.name
        contract.payment_terms = cmd.payment_terms
        apply_contract_status(contract, "DRAFT")
    else:
        existing = (
            db.query(Contract.id)
            .filter(Contract.tenant_id == flow.tenant_id, Contract.quote_id == v.id)
            .first()
        )
        if existing:
            raise ValueError("该报价版本已有合同，请先核对原合同")
        contract = create_from_quote(db, user, q, v, cmd)
        old = None
    contract.contract_subject = cmd.acceptance
    contract.delivery_terms = cmd.delivery_terms
    contract.tenant_id = user.tenant_id
    db.flush()
    flow.contract_id = contract.id
    flow.data["contract"] = dict(
        number=contract.contract_code,
        name=contract.contract_name,
        payment_terms=contract.payment_terms,
        delivery_terms=contract.delivery_terms,
        acceptance=contract.contract_subject,
    )
    if old is not None:
        log_contract_operation(
            db,
            contract,
            SalesOperationType.UPDATE,
            user,
            old_value=old,
            new_value=contract_audit_value(contract),
            operation_desc="修订未审批合同条款",
        )
    else:
        move(db, flow, "CONTRACT")


def register_signature(db, user, ticket, flow, cmd):
    expect(flow, "CONTRACT_REVIEW")
    demand(db, user, "contract:sign", "cost:read")
    approval(db, flow, "QUOTE", passed=True)
    approval(db, flow, "CONTRACT", passed=True)
    contract = contract_for(db, flow)
    if not check_sales_data_permission(contract, user, db, "sales_owner_id"):
        raise HTTPException(403, "无权登记此合同")
    if normalize_contract_status(contract.status) != "APPROVED" or contract.project_id:
        raise ValueError("仅可登记已审批且尚未签署的合同，请核对原记录")
    if not cmd.verified or cmd.signed_on > date.today():
        raise ValueError("请核对线下已签原件和实际签署日期，不能登记未来日期")
    old = contract_audit_value(contract)
    contract.customer_contract_no = cmd.customer_reference
    contract.signing_date = cmd.signed_on
    apply_contract_status(contract, "SIGNED")
    log_contract_operation(
        db,
        contract,
        SalesOperationType.STATUS_CHANGE,
        user,
        old_value=old,
        new_value=contract_audit_value(contract),
        operation_desc="登记已签合同",
        remark=cmd.file_reference,
    )
    flow.data["signature"] = dict(
        date=cmd.signed_on.isoformat(),
        customer_reference=cmd.customer_reference,
        file_reference=cmd.file_reference,
        recorded_by=user.id,
    )
    move(db, flow, "SIGNED")


def withdraw(db, user, flow, cmd):
    """撤回仍在审批的当前版本，保留审批轨迹并按原规则修订。"""
    expect(flow, "QUOTE_REVIEW", "CONTRACT_REVIEW")
    quote = flow.status == "QUOTE_REVIEW"
    kind = "QUOTE" if quote else "CONTRACT"
    demand(db, user, "quote:create" if quote else "contract:create", "cost:read")
    instance = approval(db, flow, kind)
    if instance.initiator_id != user.id or flow.owner_id != user.id:
        raise HTTPException(403, "仅允许原发起人撤回")
    if instance.status != "PENDING":
        raise ValueError("只能撤回待审批的单据")
    if quote:
        q, version = quote_pair(db, flow)
        entity, owner_column = q, "owner_id"
    else:
        entity, owner_column = contract_for(db, flow), "sales_owner_id"
    if not check_sales_data_permission(entity, user, db, owner_column):
        raise HTTPException(403, "当前账号无权撤回该单据")
    BoundApprovalEngine(db, flow).withdraw(instance.id, user.id, comment=cmd.comment)
    db.refresh(instance)
    if instance.status != "CANCELLED":
        raise ValueError("未撤回审批，已取消本次操作")
    if quote:
        version.approval_status = "CANCELLED"


def reopen(db, user, flow):
    demand(db, user, "cost:read")
    expect(flow, "QUOTED", "QUOTE_REVIEW", "CONTRACT_REVIEW")
    if flow.status == "CONTRACT_REVIEW":
        demand(db, user, "contract:create")
        if approval(db, flow, "CONTRACT").status not in (
            "REJECTED",
            "WITHDRAWN",
            "CANCELLED",
        ):
            raise ValueError("请先等待驳回或撤回合同")
        flow.contract_approval_id = None
        move(db, flow, "CONTRACT")
        return
    demand(db, user, "quote:create")
    if flow.status == "QUOTE_REVIEW" and approval(db, flow, "QUOTE").status not in (
        "REJECTED",
        "WITHDRAWN",
        "CANCELLED",
    ):
        raise ValueError("请先等待驳回或撤回报价")
    quote = (
        db.query(Quote).filter(Quote.id == flow.quote_id, tenant(Quote, user)).first()
    )
    if not quote or quote.status not in ("DRAFT", "REJECTED"):
        raise ValueError("不可替换已生效报价")
    if db.query(Contract.id).filter(Contract.quote_id == flow.quote_version_id).first():
        raise ValueError("已有合同引用报价，不能替换")
    quote.status = "CANCELLED"
    flow.cost_draft_id = flow.quote_id = flow.quote_version_id = (
        flow.quote_approval_id
    ) = None
    flow.data.pop("sales", None)
    move(db, flow, "PLANNED")
