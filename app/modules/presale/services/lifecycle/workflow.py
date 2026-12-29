"""售前贯通流程。工单、业务单据和追溯事件在一次外部事务内提交。"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.common.query_filters import apply_pagination
from app.models.approval import ApprovalInstance, ApprovalTask
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket as Ticket
from app.modules.presale.models.lifecycle import (
    PresaleFlow as Flow,
    PresaleEvent as Event,
    PresaleSource as Source,
)
from app.modules.presale.services.project_library import tenant
from app.modules.presale.services.costed_quote import omit_unused_loss
from . import commerce, engineering, requirements
from .access import (
    demand,
    compact_ticket,
    participant,
    ticket_for,
    workflow_for,
    owner_only,
    assigned_tasks,
    approval_access,
    flow_permissions,
)

logger = logging.getLogger(__name__)


def digest(command, sources=()):
    payload = command.model_dump(mode="json", exclude={"key"})
    if payload.get("line_model") is None:
        payload.pop("line_model", None)
    if payload.get("action") == "cost":
        omit_unused_loss(payload["items"])
    payload["sources"] = [
        (s.name, s.kind, hashlib.sha256(s.raw).hexdigest()) for s in sources
    ]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _references(flow):
    return {
        k: getattr(flow, k)
        for k in (
            "analysis_id",
            "solution_id",
            "cost_draft_id",
            "quote_id",
            "quote_version_id",
            "quote_approval_id",
            "contract_id",
            "contract_approval_id",
            "project_id",
            "case_id",
        )
    }


def approval_summary(db, user, flow, can_cost):
    if flow.status not in ("QUOTE_REVIEW", "CONTRACT_REVIEW"):
        return None
    quote = flow.status == "QUOTE_REVIEW"
    kind = "QUOTE" if quote else "CONTRACT"
    record = commerce.approval(db, flow, kind)
    tasks = (
        db.query(ApprovalTask)
        .filter(
            tenant(ApprovalTask, user),
            ApprovalTask.instance_id == record.id,
            ApprovalTask.task_type == "APPROVAL",
        )
        .order_by(ApprovalTask.id)
        .all()
    )
    return dict(
        kind=kind,
        id=record.id,
        number=record.instance_no,
        status=record.status,
        steps=[
            dict(
                id=t.id,
                node=t.node.node_name if t.node else "",
                status=t.status,
                assignee=t.assignee_name
                or (t.assignee.real_name if t.assignee else None),
                mine=t.assignee_id == user.id
                and t.status == "PENDING"
                and record.initiator_id != user.id
                and record.status == "PENDING"
                and record.current_node_id == t.node_id,
                action=t.action,
                comment=t.comment if can_cost or t.assignee_id == user.id else None,
            )
            for t in tasks
        ],
    )


def view(db, user, ticket_id):
    ticket = ticket_for(db, user, ticket_id, assigned_approval=True)
    flow = workflow_for(db, user, ticket_id)
    member = participant(db, user, ticket)
    assigned = bool(flow and assigned_tasks(db, user, flow))
    if not member and not assigned:
        raise HTTPException(404, "未找到可访问的工单")
    perms = flow_permissions(db, user, ticket, flow, member)
    can_cost = perms["cost"]
    if not perms["tickets"] and not assigned:
        raise HTTPException(404, "未找到可访问的工单")
    result = dict(
        ticket=compact_ticket(ticket),
        permissions=perms,
        status="NEW",
        revision=0,
        data={},
        events=[],
        refs={},
        approval=None,
    )
    if not flow:
        result["prefill"] = ticket.description or ""
        return result
    data = dict(flow.data)
    from . import config_tiers as tier_svc

    if tier_svc.table_ready(db) and member:
        tier_svc.ensure_legacy_tier(db, flow)
        data["config_tiers"] = tier_svc.comparison_view(
            db, flow, include_cost=can_cost
        )
    if not member:
        data = {
            key: data[key]
            for key in ("estimate", "review", "contract", "sales", "config_tiers")
            if key in data
        }
        if "config_tiers" in data:
            data["config_tiers"] = tier_svc.comparison_view(
                db, flow, include_cost=False
            )
    if not can_cost:
        for key in (
            "estimate",
            "plan",
            "contract",
            "sales",
            "feedback",
            "review",
            "signature",
        ):
            data.pop(key, None)
        if "config_tiers" in data:
            data["config_tiers"] = tier_svc.comparison_view(
                db, flow, include_cost=False
            )
        if (
            perms["review"]
            and flow.status in ("REVIEW", "ENGINEERED")
            and not perms["owner"]
        ):
            original = flow.data
            estimate = original["estimate"]
            plan = original["plan"]
            basis = plan["materials"] + plan["labor"]
            data["technical"] = {
                "overview": estimate["overview"],
                "estimated_hours": estimate["estimated_hours"],
                "lead_days": estimate["lead_days"],
                "line_scope":(estimate["request"].get("line_model") or {}).get("scope_note"),
                "parts": [
                    {
                        key: line[key]
                        for key in ("name", "quantity", "unit", "description")
                    }
                    for line in estimate["pricing"]["items"]
                ],
                "omitted": [
                    dict(name=basis[int(idx)]["name"], reason=reason)
                    for idx, reason in estimate["excluded"].items()
                ],
                "risks": plan["risks"],
                "hour_basis": plan["hour_basis"],
            }
            if flow.status == "ENGINEERED":
                data["review"] = original["review"]
        if assigned:
            # 对应销售待办原有可见字段。只组装白名单，绝不返回物料成本、取价原单或附件。
            original = flow.data
            summary = {
                "total": original["estimate"]["pricing"]["total"],
                "number": original["sales"]["number"],
                "version": original["sales"]["version"],
                "lead_days": original["estimate"]["lead_days"],
            }
            if flow.status == "QUOTE_REVIEW":
                summary["gross_margin"] = original["estimate"]["pricing"][
                    "gross_margin"
                ]
                summary["margin_policy"] = original["estimate"]["margin_policy"]
            else:
                contract = original["contract"]
                summary["contract"] = {
                    key: contract[key]
                    for key in (
                        "name",
                        "number",
                        "delivery_terms",
                        "payment_terms",
                        "acceptance",
                    )
                }
            data["approval_brief"] = summary
    if not perms["feedback"]:
        data.pop("feedback", None)
    if flow.project_id and not perms["project_visible"]:
        data.pop("handover", None)
    if not perms["bom_enabled"]:
        for name in ("estimate", "plan", "technical", "handover"):
            data.pop(name, None)
    result.update(
        status=flow.status,
        revision=flow.revision,
        id=flow.id,
        data=data,
        unknown_values=sorted(requirements.UNKNOWN)
        if flow.status == "ANALYZED"
        else [],
        refs=_references(flow) if member else {},
        approval=approval_summary(db, user, flow, can_cost)
        if can_cost or assigned
        else None,
        owner_id=flow.owner_id,
    )
    if member:
        result["events"] = [
            dict(
                revision=e.revision,
                status=e.status,
                operator=e.operator_name,
                action=e.action,
                at=e.created_at,
                comment=e.comment if can_cost else None,
            )
            for e in db.query(Event)
            .filter(tenant(Event, user), Event.flow_id == flow.id)
            .order_by(Event.revision.desc())
            .limit(100)
        ]
    return result


def inbox(db, user, pagination):
    demand(db, user)
    kinds = [k for k in ("QUOTE", "CONTRACT") if approval_access(db, user, k)]
    if not kinds:
        raise HTTPException(403, "当前账号没有可办理的审批类型")
    q = (
        db.query(ApprovalTask, ApprovalInstance, Flow, Ticket)
        .join(ApprovalInstance, ApprovalInstance.id == ApprovalTask.instance_id)
        .join(
            Flow,
            or_(
                (Flow.quote_approval_id == ApprovalInstance.id)
                & (Flow.status == "QUOTE_REVIEW"),
                (Flow.contract_approval_id == ApprovalInstance.id)
                & (Flow.status == "CONTRACT_REVIEW"),
            ),
        )
        .join(Ticket, Flow.ticket_id == Ticket.id)
        .filter(
            tenant(ApprovalTask, user),
            tenant(ApprovalInstance, user),
            tenant(Flow, user),
            tenant(Ticket, user),
            ApprovalInstance.entity_type.in_(kinds),
            ApprovalInstance.status == "PENDING",
            ApprovalInstance.current_node_id == ApprovalTask.node_id,
            ApprovalTask.assignee_id == user.id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.task_type == "APPROVAL",
            ApprovalInstance.initiator_id != user.id,
        )
    )
    total = q.count()
    rows = apply_pagination(
        q.order_by(ApprovalTask.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response(
        [
            dict(
                **compact_ticket(t),
                task_id=task.id,
                instance_no=i.instance_no,
                status=f.status,
                revision=f.revision,
            )
            for task, i, f, t in rows
        ],
        total,
    )


def source_for(db, user, ticket_id, source_id):
    ticket_for(db, user, ticket_id)
    from .access import entry_permissions

    if not entry_permissions(db, user)["tickets"]:
        raise HTTPException(404, "未找到可访问的工单资料")
    row = (
        db.query(Source)
        .join(Flow, Flow.id == Source.flow_id)
        .filter(
            tenant(Flow, user),
            tenant(Source, user),
            Flow.ticket_id == ticket_id,
            Source.id == source_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "未找到工单资料")
    return row


def _checked_replay(db, user, flow, cmd, fingerprint):
    if not flow:
        return None
    previous = (
        db.query(Event)
        .filter(
            Event.flow_id == flow.id,
            Event.tenant_id == user.tenant_id,
            Event.request_key == str(cmd.key),
        )
        .first()
    )
    if not previous:
        return None
    if previous.request_digest != fingerprint or previous.operator_id != user.id:
        raise HTTPException(409, "请求号已被使用，请刷新页面后重试")
    return dict(
        ticket_id=flow.ticket_id,
        revision=previous.revision,
        status=previous.status,
        replayed=True,
    )


def preflight(db, user, ticket_id, cmd, fingerprint):
    ticket = ticket_for(db, user, ticket_id, assigned_approval=cmd.action == "decision")
    flow = workflow_for(db, user, ticket_id)
    replay = _checked_replay(db, user, flow, cmd, fingerprint)
    if replay:
        return replay
    if (flow.revision if flow else 0) != cmd.revision:
        raise HTTPException(409, "工单已更新，请刷新后按最新版本处理")
    if not flow and cmd.action != "intake":
        raise HTTPException(409, "请先录入询盘")
    if cmd.action == "intake":
        demand(db, user, "quote:create")
        if ticket.project_id or ticket.status in (
            "REJECTED",
            "CANCELLED",
            "CLOSED",
            "COMPLETED",
        ):
            raise HTTPException(409, "该工单已经结束或关联了项目，请从有效工单发起询盘")
        if flow:
            owner_only(flow, user)
            engineering.expect(flow, "ANALYZED")
    return None


def execute(outer, user, ticket_id, cmd, fingerprint, process):
    """原服务中的 commit 仅提交内部 Session，最外层才统一落库。"""
    uid = user.id
    try:
        replay = preflight(outer, user, ticket_id, cmd, fingerprint)
        if replay:
            return replay
        with Session(
            bind=outer.connection(),
            join_transaction_mode="rollback_only",
            expire_on_commit=False,
        ) as db:
            actor = db.get(User, uid)
            ticket = ticket_for(
                db, actor, ticket_id, assigned_approval=cmd.action == "decision"
            )
            flow = workflow_for(db, actor, ticket_id)
            if not flow:
                if cmd.revision != 0 or cmd.action != "intake":
                    raise ValueError("请先创建流程")
                flow = Flow(
                    tenant_id=actor.tenant_id,
                    ticket_id=ticket.id,
                    owner_id=uid,
                    data={},
                    status="NEW",
                )
                db.add(flow)
                db.flush()
            if cmd.action not in (
                "engineering",
                "decision",
                "feedback",
                "handover",
                "register-signature",
            ):
                owner_only(flow, actor)
            if cmd.action != "intake" and (
                flow.data.get("customer_id") != ticket.customer_id
                or flow.data.get("opportunity_id") != ticket.opportunity_id
            ):
                raise ValueError("工单客户或商机已变化，不能沿用原方案")
            claimed = (
                db.query(Flow)
                .filter(
                    tenant(Flow, actor),
                    Flow.id == flow.id,
                    Flow.revision == cmd.revision,
                )
                .update(
                    {Flow.revision: cmd.revision + 1, Flow.updated_at: datetime.now()},
                    synchronize_session=False,
                )
            )
            if claimed != 1:
                raise HTTPException(409, "存在并发更新，请重新打开工单")
            db.refresh(flow)
            process(db, actor, ticket, flow, cmd)
            flag_modified(flow, "data")
            db.add(
                Event(
                    flow_id=flow.id,
                    tenant_id=actor.tenant_id,
                    request_key=str(cmd.key),
                    revision=flow.revision,
                    request_digest=fingerprint,
                    action=cmd.action,
                    status=flow.status,
                    operator_id=uid,
                    operator_name=actor.real_name or actor.username,
                    comment=getattr(cmd, "comment", None)
                    or getattr(cmd, "confirmation", None),
                    snapshot=dict(refs=_references(flow), data=flow.data),
                )
            )
            db.flush()
            outcome = dict(
                ticket_id=ticket.id,
                revision=flow.revision,
                status=flow.status,
                replayed=False,
            )
            db.commit()
        outer.commit()
        outer.expire_all()
        return outcome
    except HTTPException:
        outer.rollback()
        raise
    except ValueError as exc:
        outer.rollback()
        raise HTTPException(422, str(exc)) from exc
    except (IntegrityError, OperationalError) as exc:
        outer.rollback()
        logger.warning(
            "售前工单事务回滚 ticket=%s action=%s type=%s",
            ticket_id,
            cmd.action,
            type(exc).__name__,
        )
        raise HTTPException(
            409, "单据冲突或数据条件不完整，未提交本次变更，请刷新核对"
        ) from exc
    except Exception:
        outer.rollback()
        raise
