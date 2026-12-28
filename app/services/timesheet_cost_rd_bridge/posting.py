# -*- coding: utf-8 -*-
"""审批通过入账与驳回/作废红字冲销（幂等）。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project import Project, ProjectCost
from app.models.rd_project import RdCost, RdProject
from app.models.timesheet import Timesheet
from app.models.timesheet_cost_rd_bridge import TimesheetCostLedger
from app.services.payroll_cost.posting import rd_labor_type, rd_total
from app.services.cost.cost_basis import sync_project_actual_cost

from .hours_guard import check_daily_hours
from .money import hours_value, labor_amount, money
from .rates import resolve_burden_rate


SOURCE_MODULE = "TIMESHEET_COST_RD_BRIDGE"
POST_SOURCE = "TCRB_LABOR"
REV_SOURCE = "TCRB_LABOR_REV"


def _fingerprint(ts: Timesheet, destination: str) -> str:
    parts = [
        destination,
        str(ts.user_id),
        str(ts.rd_project_id or ts.project_id or ""),
        ts.work_date.isoformat() if ts.work_date else "",
        str(hours_value(ts.hours)),
        ts.overtime_type or "NORMAL",
    ]
    return "|".join(parts)


def _active_post(db: Session, tenant_id: int, timesheet_id: int) -> Optional[TimesheetCostLedger]:
    return (
        db.query(TimesheetCostLedger)
        .filter(
            TimesheetCostLedger.tenant_id == tenant_id,
            TimesheetCostLedger.timesheet_id == timesheet_id,
            TimesheetCostLedger.entry_kind == "POST",
            TimesheetCostLedger.status == "ACTIVE",
        )
        .first()
    )


def _next_generation(db: Session, tenant_id: int, timesheet_id: int) -> int:
    current = (
        db.query(func.coalesce(func.max(TimesheetCostLedger.generation), 0))
        .filter(
            TimesheetCostLedger.tenant_id == tenant_id,
            TimesheetCostLedger.timesheet_id == timesheet_id,
        )
        .scalar()
    )
    return int(current or 0) + 1


def _destination(ts: Timesheet) -> str:
    if ts.rd_project_id:
        return "RD"
    if ts.project_id:
        return "PROJECT"
    raise HTTPException(422, "工时未关联客户项目或研发课题，无法自动归集")


def _load_approved(db: Session, timesheet_id: int, tenant_id: Optional[int]) -> Timesheet:
    ts = db.query(Timesheet).filter(Timesheet.id == timesheet_id).first()
    if not ts:
        raise HTTPException(404, "工时记录不存在")
    if tenant_id is not None and ts.tenant_id != tenant_id:
        raise HTTPException(403, "跨租户访问被拒绝")
    if ts.status != "APPROVED":
        raise HTTPException(422, "仅已审批工时可入账")
    if not ts.tenant_id:
        raise HTTPException(400, "工时缺少租户，无法入账")
    return ts


def _write_project_cost(
    db: Session, ts: Timesheet, amount: Decimal, actor_id: Optional[int]
) -> ProjectCost:
    project = (
        db.query(Project)
        .filter(Project.id == ts.project_id, Project.tenant_id == ts.tenant_id)
        .with_for_update()
        .first()
    )
    if not project:
        raise HTTPException(409, "客户项目不存在或不属于当前租户")
    cost = ProjectCost(
        tenant_id=ts.tenant_id,
        project_id=project.id,
        cost_type="LABOR",
        cost_category="LABOR",
        cost_basis="ACTUAL",
        source_module=SOURCE_MODULE,
        source_type=POST_SOURCE,
        source_id=ts.id,
        source_no=f"TCRB#{ts.id}",
        amount=amount,
        tax_amount=Decimal("0.00"),
        cost_date=ts.work_date,
        description=f"工时审批入账 · TS#{ts.id}",
        created_by=actor_id,
    )
    db.add(cost)
    db.flush()
    sync_project_actual_cost(db, project.id)
    return cost


def _write_rd_cost(
    db: Session, ts: Timesheet, amount: Decimal, rate: Decimal, hours: Decimal
) -> RdCost:
    rd = (
        db.query(RdProject)
        .filter(RdProject.id == ts.rd_project_id, RdProject.tenant_id == ts.tenant_id)
        .with_for_update()
        .first()
    )
    if not rd:
        raise HTTPException(409, "研发课题不存在或不属于当前租户")
    if ts.project_id and rd.linked_project_id and rd.linked_project_id != ts.project_id:
        raise HTTPException(409, "研发工时归属客户项目不一致")
    cost = RdCost(
        tenant_id=ts.tenant_id,
        rd_project_id=rd.id,
        cost_no=f"TCRB-{uuid4().hex[:16]}",
        cost_type_id=rd_labor_type(db, ts.tenant_id).id,
        cost_date=ts.work_date,
        cost_amount=amount,
        cost_description=f"工时审批入账 · TS#{ts.id}",
        user_id=ts.user_id,
        hours=hours,
        hourly_rate=rate,
        source_type="TIMESHEET",
        source_id=ts.id,
        status="APPROVED",
    )
    db.add(cost)
    db.flush()
    rd_total(db, rd.id)
    return cost


def _write_project_reverse(
    db: Session, post: TimesheetCostLedger, actor_id: Optional[int]
) -> ProjectCost:
    cost = ProjectCost(
        tenant_id=post.tenant_id,
        project_id=post.project_id,
        cost_type="LABOR",
        cost_category="LABOR",
        cost_basis="ACTUAL",
        source_module=SOURCE_MODULE,
        source_type=REV_SOURCE,
        source_id=post.timesheet_id,
        source_no=f"TCRB-REV#{post.timesheet_id}G{post.generation}",
        amount=money(-abs(post.amount)),
        tax_amount=Decimal("0.00"),
        cost_date=post.work_date,
        description=f"工时冲销 · TS#{post.timesheet_id} · ledger#{post.id}",
        created_by=actor_id,
    )
    db.add(cost)
    db.flush()
    sync_project_actual_cost(db, post.project_id)
    return cost


def _write_rd_reverse(db: Session, post: TimesheetCostLedger) -> RdCost:
    cost = RdCost(
        tenant_id=post.tenant_id,
        rd_project_id=post.rd_project_id,
        cost_no=f"TCRB-REV-{uuid4().hex[:16]}",
        cost_type_id=rd_labor_type(db, post.tenant_id).id,
        cost_date=post.work_date,
        cost_amount=money(-abs(post.amount)),
        cost_description=f"工时冲销 · TS#{post.timesheet_id} · ledger#{post.id}",
        user_id=post.user_id,
        hours=post.hours,
        hourly_rate=post.base_hourly_rate,
        source_type="TIMESHEET_REV",
        source_id=post.timesheet_id,
        status="APPROVED",
    )
    db.add(cost)
    db.flush()
    rd_total(db, post.rd_project_id)
    return cost


def _guard_hours(db: Session, ts: Timesheet) -> None:
    check_daily_hours(
        db, ts.tenant_id, ts.user_id, ts.work_date, exclude_id=ts.id, hard_block=True
    )
    check_daily_hours(
        db,
        ts.tenant_id,
        ts.user_id,
        ts.work_date,
        extra_hours=ts.hours,
        exclude_id=ts.id,
        hard_block=True,
    )


def _idempotent_hit(existing: TimesheetCostLedger, fp: str) -> Dict[str, Any]:
    if existing.fingerprint != fp:
        raise HTTPException(409, "工时内容已变更，请先冲销后再重新入账")
    return {
        "success": True,
        "idempotent": True,
        "ledger_id": existing.id,
        "destination": existing.destination,
        "amount": existing.amount,
    }


def _create_post_ledger(
    db: Session,
    ts: Timesheet,
    dest: str,
    fp: str,
    base_rate: Decimal,
    burden: Decimal,
    rate_source: str,
    amount: Decimal,
    hours: Decimal,
    project_cost_id: Optional[int],
    rd_cost_id: Optional[int],
    actor_id: Optional[int],
) -> TimesheetCostLedger:
    entry = TimesheetCostLedger(
        tenant_id=ts.tenant_id,
        timesheet_id=ts.id,
        generation=_next_generation(db, ts.tenant_id, ts.id),
        entry_kind="POST",
        destination=dest,
        project_id=ts.project_id if dest == "PROJECT" else None,
        rd_project_id=ts.rd_project_id if dest == "RD" else None,
        user_id=ts.user_id,
        work_date=ts.work_date,
        hours=hours,
        overtime_type=ts.overtime_type or "NORMAL",
        base_hourly_rate=base_rate,
        burden_factor=burden,
        amount=amount,
        rate_source=rate_source,
        project_cost_id=project_cost_id,
        rd_cost_id=rd_cost_id,
        status="ACTIVE",
        fingerprint=fp,
        created_by=actor_id,
    )
    db.add(entry)
    db.flush()
    return entry


def post_on_approval(
    db: Session,
    timesheet_id: int,
    tenant_id: Optional[int] = None,
    actor_id: Optional[int] = None,
) -> Dict[str, Any]:
    """审批通过：按项目类型分流入账，幂等防重。"""
    ts = _load_approved(db, timesheet_id, tenant_id)
    _guard_hours(db, ts)
    dest = _destination(ts)
    fp = _fingerprint(ts, dest)
    existing = _active_post(db, ts.tenant_id, ts.id)
    if existing:
        return _idempotent_hit(existing, fp)

    base_rate, burden, rate_source = resolve_burden_rate(
        db, ts.tenant_id, ts.user_id, ts.work_date
    )
    amount = labor_amount(ts.hours, base_rate, burden, ts.overtime_type or "NORMAL")
    hours = hours_value(ts.hours)
    if dest == "RD":
        rd_cost_id = _write_rd_cost(db, ts, amount, money(base_rate * burden), hours).id
        project_cost_id = None
    else:
        project_cost_id = _write_project_cost(db, ts, amount, actor_id).id
        rd_cost_id = None
    entry = _create_post_ledger(
        db,
        ts,
        dest,
        fp,
        base_rate,
        burden,
        rate_source,
        amount,
        hours,
        project_cost_id,
        rd_cost_id,
        actor_id,
    )
    return {
        "success": True,
        "idempotent": False,
        "ledger_id": entry.id,
        "destination": dest,
        "amount": amount,
        "rate_source": rate_source,
    }


def _create_reverse_ledger(
    db: Session,
    post: TimesheetCostLedger,
    project_cost_id: Optional[int],
    rd_cost_id: Optional[int],
    actor_id: Optional[int],
    remark: Optional[str],
) -> TimesheetCostLedger:
    rev = TimesheetCostLedger(
        tenant_id=post.tenant_id,
        timesheet_id=post.timesheet_id,
        generation=post.generation,
        entry_kind="REVERSE",
        destination=post.destination,
        project_id=post.project_id,
        rd_project_id=post.rd_project_id,
        user_id=post.user_id,
        work_date=post.work_date,
        hours=post.hours,
        overtime_type=post.overtime_type,
        base_hourly_rate=post.base_hourly_rate,
        burden_factor=post.burden_factor,
        amount=money(-abs(post.amount)),
        rate_source=post.rate_source,
        project_cost_id=project_cost_id,
        rd_cost_id=rd_cost_id,
        reverses_entry_id=post.id,
        status="ACTIVE",
        fingerprint=post.fingerprint + "|REV",
        remark=remark or "红字冲销",
        created_by=actor_id,
    )
    post.status = "REVERSED"
    db.add(rev)
    db.flush()
    return rev


def reverse_on_void(
    db: Session,
    timesheet_id: int,
    tenant_id: Optional[int] = None,
    actor_id: Optional[int] = None,
    remark: Optional[str] = None,
) -> Dict[str, Any]:
    """驳回/反审/作废：等额红字冲销，不物理删除。"""
    ts = db.query(Timesheet).filter(Timesheet.id == timesheet_id).first()
    if not ts:
        raise HTTPException(404, "工时记录不存在")
    if tenant_id is not None and ts.tenant_id != tenant_id:
        raise HTTPException(403, "跨租户访问被拒绝")
    if not ts.tenant_id:
        raise HTTPException(400, "工时缺少租户")
    post = _active_post(db, ts.tenant_id, ts.id)
    if not post:
        return {"success": True, "reversed": False, "message": "无有效入账，无需冲销"}
    if post.destination == "PROJECT":
        project_cost_id = _write_project_reverse(db, post, actor_id).id
        rd_cost_id = None
    else:
        project_cost_id = None
        rd_cost_id = _write_rd_reverse(db, post).id
    rev = _create_reverse_ledger(db, post, project_cost_id, rd_cost_id, actor_id, remark)
    return {
        "success": True,
        "reversed": True,
        "ledger_id": rev.id,
        "amount": rev.amount,
        "original_ledger_id": post.id,
    }


def _period_posted_ids(db: Session, tenant_id: int, start, end) -> set:
    return {
        r[0]
        for r in db.query(TimesheetCostLedger.timesheet_id)
        .filter(
            TimesheetCostLedger.tenant_id == tenant_id,
            TimesheetCostLedger.entry_kind == "POST",
            TimesheetCostLedger.status == "ACTIVE",
            TimesheetCostLedger.work_date >= start,
            TimesheetCostLedger.work_date <= end,
        )
        .all()
    }


def _approved_in_period(db: Session, tenant_id: int, start, end):
    return (
        db.query(Timesheet)
        .filter(
            Timesheet.tenant_id == tenant_id,
            Timesheet.status == "APPROVED",
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
            (Timesheet.project_id.isnot(None)) | (Timesheet.rd_project_id.isnot(None)),
        )
        .order_by(Timesheet.id)
        .all()
    )


def sync_unposted(
    db: Session, tenant_id: int, period: str, actor_id: Optional[int] = None
) -> Dict[str, Any]:
    """核对未入账的已审批工时并一键同步。"""
    from app.common.date_range import get_month_range_by_ym

    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    try:
        year, month = map(int, period.split("-"))
        start, end = get_month_range_by_ym(year, month)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "请选择有效会计月份 YYYY-MM") from exc
    posted_ids = _period_posted_ids(db, tenant_id, start, end)
    created, skipped, errors = [], [], []
    for ts in _approved_in_period(db, tenant_id, start, end):
        if ts.id in posted_ids:
            skipped.append(ts.id)
            continue
        try:
            result = post_on_approval(db, ts.id, tenant_id=tenant_id, actor_id=actor_id)
            created.append({"timesheet_id": ts.id, **result})
        except HTTPException as exc:
            errors.append({"timesheet_id": ts.id, "detail": exc.detail})
    return {
        "success": True,
        "period": period,
        "created_count": len(created),
        "skipped_count": len(skipped),
        "error_count": len(errors),
        "created": created,
        "errors": errors,
    }


def list_unposted(db: Session, tenant_id: int, period: str) -> List[Dict[str, Any]]:
    """列出会计月内已审批但未入账的工时。"""
    from app.common.date_range import get_month_range_by_ym

    year, month = map(int, period.split("-"))
    start, end = get_month_range_by_ym(year, month)
    posted_ids = _period_posted_ids(db, tenant_id, start, end)
    rows = (
        db.query(Timesheet)
        .filter(
            Timesheet.tenant_id == tenant_id,
            Timesheet.status == "APPROVED",
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
            (Timesheet.project_id.isnot(None)) | (Timesheet.rd_project_id.isnot(None)),
        )
        .order_by(Timesheet.work_date, Timesheet.id)
        .all()
    )
    return [
        {
            "timesheet_id": ts.id,
            "user_id": ts.user_id,
            "user_name": ts.user_name,
            "work_date": ts.work_date.isoformat(),
            "hours": hours_value(ts.hours),
            "project_id": ts.project_id,
            "rd_project_id": ts.rd_project_id,
            "destination": "RD" if ts.rd_project_id else "PROJECT",
        }
        for ts in rows
        if ts.id not in posted_ids
    ]
