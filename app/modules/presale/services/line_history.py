"""按项目归集风险经验。以实际明细为总数，工程变更和返工仅标注其中的增量归因。"""

from __future__ import annotations
from collections import defaultdict
from decimal import Decimal
from typing import Literal
from uuid import UUID
import json

from fastapi import HTTPException
from pydantic import Field, StrictBool, model_validator
from sqlalchemy import func
from app.models.acceptance import AcceptanceOrder, AcceptanceIssue
from app.models.project import Project, ProjectCost, FinancialProjectCost
from app.models.timesheet import Timesheet
from app.models.payroll_cost import CostDocument, PayrollPeriod
from app.models.production.quality_inspection import ReworkOrder
from app.models.production.work_order import WorkOrder
from app.models.issue import Issue
from app.models.installation_dispatch import InstallationDispatchOrder
from importlib import import_module
from app.services.payroll_cost.rules import TYPES
from app.modules.presale.models.lifecycle import PresaleFlow
from app.services.cost.cost_basis import (
    actual_project_cost_filter,
    additional_financial_filter,
)
from app.services.cost.documents import persist
from app.services.payroll_cost.locking import has_table
from app.services.payroll_cost.rules import digest, Input, cents, dec
from . import project_library as lib
from .line_cost import Profile, Money, Cause, comparable, text_money


class Attribution(Input):
    cost_id: int = Field(gt=0)
    amount: Money


class Incident(Input):
    code: str = Field(min_length=2, max_length=80)
    cause: Cause
    owner: Literal["CLIENT", "INTERNAL", "VENDOR", "SHARED", "OTHER"]
    stage: Literal["DESIGN", "UNIT", "FAT", "SITE", "RAMP", "SAT", "SUPPORT", "PM"]
    issue: str = Field(min_length=3, max_length=400)
    lesson: str = Field(min_length=3, max_length=400)
    delay_days: int = Field(default=0, ge=0, le=3650)
    extra_hours: Decimal = Field(default=0, ge=0, le=100000, decimal_places=2)
    travel_days: int = Field(default=0, ge=0, le=100000)
    ecn_ids: list[int] = Field(default_factory=list, max_length=100)
    costs: list[Attribution] = Field(default_factory=list, max_length=300)
    evidence: str = Field(min_length=2, max_length=200)
    recovery: Money = Decimal(0)
    recovery_evidence: str = Field(default="", max_length=150)
    no_cost_reason: str = Field(default="", max_length=250)


class Capture(Input):
    profile: Profile
    basis: str = Field(pattern="^[0-9a-f]{64}$")
    source_ref: str = Field(min_length=3, max_length=180)
    baseline: Money
    incidents: list[Incident] = Field(default_factory=list, max_length=100)
    no_incidents: str = Field(default="", max_length=300)
    exclusions: str = Field(default="", max_length=500)
    verified: StrictBool

    @model_validator(mode="after")
    def check(self):
        if self.baseline <= 0 or not self.verified:
            raise ValueError("请核实原始报价成本、范围和原单")
        if (
            (not self.incidents and len(self.no_incidents) < 4)
            or self.incidents
            and self.no_incidents
        ):
            raise ValueError("请登记实际风险事件，或注明未发生增量的核查依据")
        return self


class Review(Input):
    decision: Literal["accept", "reject", "withdraw"]
    comment: str = Field(min_length=3, max_length=250)
    key: UUID


def guard(db, user):
    from .lifecycle.access import demand

    demand(
        db,
        user,
        "knowledge:read",
        "cost:read",
        "project:read",
        "acceptance:read",
        "timesheet:read",
    )
    if not has_table(db, CostDocument):
        raise HTTPException(503, "请先执行人工核算与成本单据迁移")


def _snap(db, tid, project, *, include_rows=False):
    """同一账期的个人工资与差旅不得在风险登记中再次加到实际成本上。"""
    pid = project.id
    costs = (
        db.query(ProjectCost)
        .filter(
            ProjectCost.tenant_id == tid,
            ProjectCost.project_id == pid,
            actual_project_cost_filter(),
        )
        .order_by(ProjectCost.id)
        .all()
    )
    actual = sum((cents(t.amount) for t in costs), 0)
    problems = []
    if lib.seeded_project(project):
        problems.append("演示项目不能用于报价校准")
    if (
        project.stage != "S9"
        and project.status != "COMPLETED"
        and not project.is_archived
    ):
        problems.append("项目尚未完工")
    order = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.tenant_id == tid,
            AcceptanceOrder.project_id == pid,
            AcceptanceOrder.acceptance_type == "FINAL",
            ~func.upper(func.coalesce(AcceptanceOrder.status, "")).in_(
                ["CANCELLED", "VOID"]
            ),
        )
        .order_by(AcceptanceOrder.id.desc())
        .first()
    )
    if not order or order.status != "COMPLETED" or order.overall_result != "PASSED":
        problems.append("未取得最新终验通过记录")
    if (
        db.query(AcceptanceIssue.id)
        .join(AcceptanceOrder, AcceptanceOrder.id == AcceptanceIssue.order_id)
        .filter(
            AcceptanceOrder.project_id == pid,
            AcceptanceOrder.tenant_id == tid,
            AcceptanceIssue.tenant_id == tid,
            AcceptanceIssue.is_blocking.is_(True),
            func.coalesce(AcceptanceIssue.status, "") != "CLOSED",
        )
        .first()
    ):
        problems.append("存在未关闭的阻塞验收问题")
    if actual <= 0 or any(not t.cost_date for t in costs):
        problems.append("实际成本为空或存在未明确日期的成本")
    separate_ecn = any(c.source_type == "ECN" for c in costs)
    if project.actual_cost is None or cents(project.actual_cost) != actual:
        problems.append("主档与实际成本明细未对平")
    if (
        db.query(FinancialProjectCost.id)
        .filter(
            FinancialProjectCost.tenant_id == tid,
            FinancialProjectCost.project_id == pid,
            additional_financial_filter(),
        )
        .first()
    ):
        problems.append("历史财务成本尚未与业务明细对齐")
    if any(
        t.source_type == "LABOR_COST"
        or (t.source_type == "WORK_ORDER" and t.cost_type == "LABOR")
        for t in costs
    ):
        problems.append("仍有人工试算未由月结替换")
    sheet = (
        db.query(Timesheet)
        .filter(
            Timesheet.tenant_id == tid,
            Timesheet.project_id == pid,
            Timesheet.rd_project_id.is_(None),
            ~func.upper(func.coalesce(Timesheet.status, "")).in_(
                ["REJECTED", "CANCELLED"]
            ),
        )
        .order_by(Timesheet.id)
        .all()
    )
    if any(
        t.status != "APPROVED"
        or t.overtime_type not in TYPES
        or not t.approve_time
        or not t.approver_id
        or t.approver_id == t.user_id
        for t in sheet
    ):
        problems.append("交付工时存在待批、缺类型或审批依据异常")
    periods = {t.work_date.strftime("%Y-%m") for t in sheet}
    jobs = []
    if periods:
        jobs = (
            db.query(PayrollPeriod.period, PayrollPeriod.current_id)
            .filter(
                PayrollPeriod.tenant_id == tid,
                PayrollPeriod.period.in_(periods),
                PayrollPeriod.status == "CLOSED",
            )
            .order_by(PayrollPeriod.period)
            .all()
        )
        if len(periods) != len(jobs):
            problems.append("受益月份尚未全部完成人工关账")
    elif not any(
        str(c.cost_type).upper() in {"人工", "人工费", "人工成本", "LABOR", "直接人工"}
        and c.amount > 0
        for c in costs
    ):
        problems.append("没有可核对的交付人工，请补齐工时或已审历史人工")
    if not any(
        str(c.cost_type).upper() in {"材料", "材料成本", "MATERIAL", "物料", "物料成本"}
        and c.amount > 0
        for c in costs
    ):
        problems.append("缺少可核对的实际物料投入")
    flow = None
    if has_table(db, PresaleFlow):
        flow = db.query(PresaleFlow).filter_by(tenant_id=tid, project_id=pid).first()
    pricing = ((flow.data.get("estimate") or {}).get("pricing") or {}) if flow else {}
    profile = (
        ((flow.data.get("estimate") or {}).get("request") or {}).get("line_model")
        if flow
        else None
    )
    model = pricing.get("line_model") or {}
    baseline = model.get("base")
    legacy_baseline = pricing.get("cost_total") if not baseline else None
    if flow and flow.status != "CLOSED":
        problems.append("关联工单尚未完成交付复盘")
    if (
        flow
        and flow.status == "CLOSED"
        and (
            not flow.data.get("feedback")
            or cents(flow.data["feedback"].get("actual_total_cost") or 0) != actual
        )
    ):
        problems.append("交付复盘金额与最新成本不一致，请先重新复盘")
    # 运行时加载 ECN 模型，避免售前模块静态依赖 ECN 模块。
    ecn_model = import_module("app.modules.ecn.models.core").Ecn
    ecn_cost_model = import_module("app.modules.ecn.models.cost_record").EcnCostRecord
    ecns = (
        db.query(ecn_model)
        .filter_by(tenant_id=tid, project_id=pid)
        .order_by(ecn_model.id)
        .all()
    )
    related = [
        dict(
            id=e.id,
            code=e.ecn_no,
            status=e.status,
            impact_days=e.schedule_impact_days,
            estimate=text_money(e.cost_impact) if e.cost_impact is not None else None,
        )
        for e in ecns
    ]
    ecn_costs = (
        db.query(ecn_cost_model)
        .filter(
            ecn_cost_model.tenant_id == tid,
            ecn_cost_model.project_id == pid,
            ecn_cost_model.ecn_id.in_([e.id for e in ecns]),
        )
        .order_by(ecn_cost_model.id)
        .all()
        if ecns
        else []
    )
    clues = dict(
        ecn=len(ecns),
        approved_ecn_costs=sum(c.approval_status == "APPROVED" for c in ecn_costs),
        incidents=db.query(Issue.id).filter_by(tenant_id=tid, project_id=pid).count(),
        dispatch=db.query(InstallationDispatchOrder.id)
        .filter_by(tenant_id=tid, project_id=pid)
        .count(),
        rework=db.query(ReworkOrder.id)
        .join(WorkOrder, ReworkOrder.original_work_order_id == WorkOrder.id)
        .filter(
            ReworkOrder.tenant_id == tid,
            WorkOrder.tenant_id == tid,
            WorkOrder.project_id == pid,
        )
        .count(),
    )
    token = digest(
        [
            tid,
            pid,
            project.stage,
            project.status,
            problems,
            baseline,
            flow.revision if flow else None,
            [order.id, order.status, order.overall_result, order.actual_end_date]
            if order
            else None,
            [
                (
                    c.id,
                    c.amount,
                    c.cost_date,
                    c.cost_type,
                    c.source_type,
                    c.source_id,
                    c.source_no,
                )
                for c in costs
            ],
            [(t.id, t.work_date, t.hours, t.status, t.overtime_type) for t in sheet],
            [tuple(r) for r in jobs],
            related,
            [
                (c.id, c.actual_amount, c.approval_status, c.voucher_no)
                for c in ecn_costs
            ],
            clues,
        ]
    )
    return dict(
        project_id=pid,
        basis=token,
        actual=str(dec(actual)),
        problems=problems,
        baseline=baseline,
        legacy_baseline=legacy_baseline,
        separate_ecn=separate_ecn,
        profile=profile["profile"] if profile else None,
        ecn=related,
        clues=clues,
        final=order.id if order else None,
        completed=str(order.actual_end_date or project.actual_end_date or "")[:10]
        if order
        else None,
        actual_hours=str(sum((t.hours for t in sheet), Decimal(0))) if sheet else None,
        estimated_hours=flow.data["estimate"].get("estimated_hours") if flow else None,
        costs=[
            dict(
                id=c.id,
                date=str(c.cost_date or ""),
                kind=c.cost_type or c.cost_category,
                amount=text_money(c.amount),
                source=c.source_type or "MANUAL",
            )
            for c in costs
        ]
        if include_rows
        else [],
    )


def latest(db, tid, pid, kind):
    return (
        db.query(CostDocument)
        .filter_by(tenant_id=tid, project_id=pid, kind=kind)
        .order_by(CostDocument.id.desc())
        .first()
    )


def readiness(db, user, project):
    """仅给按可见范围检索的项目生成缺项提示。不回传历史明细或薪酬。"""
    source = _snap(db, user.tenant_id, project)
    sample = latest(db, user.tenant_id, project.id, "LINE_SAMPLE")
    review = latest(db, user.tenant_id, project.id, "LINE_REVIEW") if sample else None
    issues = list(source["problems"])
    if lib.seeded_project(project):
        status = "演示数据"
    elif issues:
        status = "补原单"
    elif not sample:
        status = "待复盘"
    elif source["basis"] != json.loads(sample.data)["form"]["basis"]:
        status = "原单有变"
    else:
        check = json.loads(review.data) if review else {}
        if (
            not review
            or check.get("sample_id") != sample.id
            or review.actor_id == sample.actor_id
        ):
            status = "待独立复核"
        else:
            status = {
                "accept": "可参与匹配",
                "reject": "已退回",
                "withdraw": "已停用",
            }.get(check.get("decision"), "待独立复核")
    return dict(status=status, problems=issues)


def details(db, user, pid):
    guard(db, user)
    project = lib.require_project(db, user, pid)
    data = _snap(db, user.tenant_id, project, include_rows=True)
    pending = latest(db, user.tenant_id, pid, "LINE_SAMPLE")
    check = latest(db, user.tenant_id, pid, "LINE_REVIEW")
    review = json.loads(check.data) if check else {}
    if not pending or review.get("sample_id") != pending.id:
        review = {}
    current = json.loads(pending.data) if pending else {}
    data.update(
        submitted=current.get("form"),
        sample_id=pending.id if pending else None,
        review=review or None,
        changed=bool(pending and current["form"]["basis"] != data["basis"]),
        can_write=lib.allowed(db, user, "knowledge:write"),
        can_review=bool(
            pending
            and pending.actor_id != user.id
            and lib.allowed(db, user, "cost:manage")
            and lib.allowed(db, user, "approval:approve")
        ),
    )
    return data


def capture(db, user, pid, form):
    from .lifecycle.access import demand

    guard(db, user)
    demand(db, user, "knowledge:write")
    project = lib.require_project(db, user, pid)
    db.query(Project.id).filter_by(id=pid).with_for_update().first()
    source = _snap(db, user.tenant_id, project, include_rows=True)
    if source["problems"]:
        raise ValueError("；".join(source["problems"]))
    if source["basis"] != form.basis:
        raise HTTPException(409, "原始成本和验收依据已变化，请刷新核对")
    if source["baseline"] and cents(source["baseline"]) != cents(form.baseline):
        raise ValueError("须使用同一核价版本的基础成本，不含当时的风险准备")
    if source["profile"] and form.profile != Profile.model_validate(source["profile"]):
        raise ValueError("请按原报价范围登记线体特征")
    if source["separate_ecn"] and len(form.exclusions) < 4:
        raise ValueError("须说明变更成本与材料、返工及人工凭证如何排重")
    if source["legacy_baseline"] and len(form.exclusions) < 4:
        raise ValueError("旧版工单请补充已剔除旧报价风险的依据")
    codes = set()
    available = {e["id"] for e in source["ecn"]}
    linked = set()
    amounts = {c["id"]: cents(c["amount"]) for c in source["costs"]}
    consumed = defaultdict(int)
    events = []
    for event in form.incidents:
        code = event.code.casefold()
        if code in codes:
            raise ValueError("同一事件须合并填写，避免重复")
        codes.add(code)
        for eid in event.ecn_ids:
            if eid not in available or eid in linked:
                raise ValueError("变更单重复、跨项目或已失效")
            linked.add(eid)
        seen = set()
        total = 0
        for row in event.costs:
            if row.cost_id in seen or row.amount <= 0 or row.cost_id not in amounts:
                raise ValueError("请核对事件成本原单、金额和重复行")
            seen.add(row.cost_id)
            consumed[row.cost_id] += cents(row.amount)
            if consumed[row.cost_id] > amounts[row.cost_id]:
                raise ValueError("同一成本单据归因合计超出实际发生金额")
            total += cents(row.amount)
        if not total and len(event.no_cost_reason) < 3:
            raise ValueError("零金额风险事件需要记录原因")
        if event.recovery and len(event.recovery_evidence) < 3:
            raise ValueError("已收回金额须有变更签价或索赔凭证")
        events.append(
            dict(
                cause=event.cause,
                gross=str(dec(total)),
                recovery=text_money(event.recovery),
            )
        )
    if (available - linked or source["clues"]["rework"]) and len(form.exclusions) < 4:
        raise ValueError("存在未关联变更或返工记录，请说明如何核对、合并或排除")
    if sum(consumed.values()) > cents(source["actual"]):
        raise ValueError("风险成本合计不能高于实际投入")
    prev = latest(db, user.tenant_id, pid, "LINE_SAMPLE")
    if prev and json.loads(prev.data)["form"] == form.model_dump(mode="json"):
        check = latest(db, user.tenant_id, pid, "LINE_REVIEW")
        if (
            not check
            or json.loads(check.data).get("sample_id") != prev.id
            or json.loads(check.data)["decision"] == "accept"
        ):
            return dict(id=prev.id, replayed=True)
    return persist(
        db,
        user,
        "LINE_SAMPLE",
        pid,
        [pid, prev.id if prev else 0, form.model_dump(mode="json")],
        dict(
            form=form.model_dump(mode="json"),
            profile=form.profile.model_dump(mode="json"),
            actual=source["actual"],
            project_id=pid,
            base=text_money(form.baseline),
            incidents=events,
            actual_hours=source["actual_hours"],
            estimated_hours=source["estimated_hours"],
        ),
    )


def verify(db, user, pid, sid, cmd):
    from .lifecycle.access import demand

    guard(db, user)
    demand(db, user, "cost:manage", "approval:approve")
    p = lib.require_project(db, user, pid)
    db.query(Project.id).filter_by(id=pid).with_for_update().first()
    row = latest(db, user.tenant_id, pid, "LINE_SAMPLE")
    if not row or row.id != sid:
        raise HTTPException(409, "复盘样本已更新，请核对最新记录")
    if row.actor_id == user.id:
        raise HTTPException(403, "复盘记录请由另一位授权人员核对")
    prior = latest(db, user.tenant_id, pid, "LINE_REVIEW")
    prior_data = json.loads(prior.data) if prior else {}
    if prior_data.get("sample_id") == sid:
        if (
            prior_data.get("key") == str(cmd.key)
            and prior_data["decision"] == cmd.decision
            and prior_data["comment"] == cmd.comment
            and prior.actor_id == user.id
        ):
            return dict(id=prior.id, replayed=True)
        if not (prior_data["decision"] == "accept" and cmd.decision == "withdraw"):
            raise HTTPException(409, "该版已复核，需另存修订版本")
    elif cmd.decision == "withdraw":
        raise HTTPException(409, "无可停用的已复核样本")
    if cmd.decision == "accept":
        current = _snap(db, user.tenant_id, p)
        if (
            current["problems"]
            or current["basis"] != json.loads(row.data)["form"]["basis"]
        ):
            raise HTTPException(409, "成本或验收依据已变动，请重新复盘")
    return persist(
        db,
        user,
        "LINE_REVIEW",
        pid,
        [sid, cmd.decision],
        dict(sample_id=sid, **cmd.model_dump(mode="json")),
    )


def samples(db, user, profile, exclude_id=None):
    guard(db, user)
    projects = lib.business_projects(lib.visible_projects(db, user))
    if exclude_id:
        projects = projects.filter(Project.id != exclude_id)
    ids = projects.with_entities(Project.id)
    docs = (
        db.query(CostDocument)
        .filter(
            CostDocument.tenant_id == user.tenant_id,
            CostDocument.project_id.in_(ids),
            CostDocument.kind.in_(("LINE_SAMPLE", "LINE_REVIEW")),
        )
        .order_by(CostDocument.id.desc())
    )
    current = {}
    for row in docs:
        current.setdefault(row.project_id, {}).setdefault(row.kind, row)
    for pid, rows in sorted(current.items(), reverse=True):
        sample = rows.get("LINE_SAMPLE")
        review = rows.get("LINE_REVIEW")
        if not sample or not review or sample.actor_id == review.actor_id:
            continue
        outcome = json.loads(review.data)
        if outcome["decision"] != "accept" or outcome["sample_id"] != sample.id:
            continue
        data = json.loads(sample.data)
        if not comparable(profile, Profile.model_validate(data["profile"])):
            continue
        basis = _snap(db, user.tenant_id, db.get(Project, pid))
        if basis["problems"] or data["form"]["basis"] != basis["basis"]:
            continue
        yield dict(
            project_id=pid,
            code=db.get(Project, pid).project_code,
            completed=basis["completed"],
            experience=data["form"]["incidents"],
            version=sample.id,
            fingerprint=sample.fingerprint,
            profile=data["profile"],
            base=data["base"],
            actual=data["actual"],
            incidents=data["incidents"],
            estimated_hours=data["estimated_hours"],
            actual_hours=data["actual_hours"],
        )


class Lookup(Input):
    ticket_id: int = Field(gt=0, strict=True)
    profile: Profile


def lookup(db, user, form, pagination):
    """明细受原项目数据范围约束。只展示复核后脱敏的教训，不下发历史工资及个人费率。"""
    from .line_cost import calibrate, percent

    guard(db, user)
    ticket = lib.require_ticket(db, user, form.ticket_id)
    records = list(samples(db, user, form.profile, ticket.project_id))
    output = calibrate(form.profile, records)
    by_type = defaultdict(list)
    for entry in records:
        for event in entry["experience"]:
            by_type[event["cause"]].append(event)
    stats = output["details"]
    for row in stats:
        events = by_type[row["cause"]]
        row.update(
            events=len(events),
            delay_days=sum(e["delay_days"] for e in events),
            travel_days=sum(e["travel_days"] for e in events),
            hours=str(sum((Decimal(e["extra_hours"]) for e in events), Decimal(0))),
            recovery=text_money(
                sum((Decimal(e["recovery"]) for e in events), Decimal(0))
            ),
        )
    begin = pagination.offset
    subset = records[begin : begin + pagination.limit]
    result = pagination.to_response(
        [
            dict(
                sample=r["version"],
                code=r["code"],
                completed=r["completed"],
                base=r["base"],
                actual=r["actual"],
                variance_pct=percent(
                    Decimal(r["actual"]) - Decimal(r["base"]), Decimal(r["base"])
                ),
                events=[
                    dict(
                        cause=e["cause"],
                        stage=e["stage"],
                        lesson=e["lesson"],
                        days=e["delay_days"],
                        travel=e["travel_days"],
                        hours=e["extra_hours"],
                        gross=r["incidents"][i]["gross"],
                    )
                    for i, e in enumerate(r["experience"])
                ],
            )
            for r in subset
        ],
        len(records),
    )
    return dict(
        count=output["count"],
        weight=percent(output["weight"], 1),
        statistics=stats,
        records=result,
        bias=percent(output["normal"], 1) if records else None,
        hours_pct=output["hours_pct"],
        hour_count=output["hour_count"],
        token=output["token"],
    )
