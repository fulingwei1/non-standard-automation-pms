# -*- coding: utf-8 -*-
"""借调/外包审批通过后的资源回写。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.capacity_load_loop import (
    CapacityConflictRecord,
    CapacityStaffingRequest,
    CapacityWeekAllocation,
)
from app.models.engineer_capacity import EngineerTaskAssignment
from app.services.capacity_load_loop.constants import (
    REQUEST_EXTERNAL,
    REQUEST_INTERNAL,
    SOURCE_ASSIGNMENT,
    SOURCE_OUTSOURCE_COVER,
    SOURCE_STAFFING,
    normalize_discipline,
)
from app.services.capacity_load_loop.errors import CapacityLoadError
from app.services.capacity_load_loop.heatmap import upsert_allocation
from app.services.capacity_load_loop.weeks import (
    clamp_weeks,
    distribute_hours_across_weeks,
    week_starts_in_range,
)


def execute_staffing_request(
    db: Session,
    tenant_id: int,
    actor_id: int,
    request_id: int,
    *,
    request_token: Optional[str] = None,
    to_dict=None,
    write_audit=None,
    get_request=None,
) -> Dict[str, Any]:
    """审批通过后回写周分配，并按最新负荷重算冲突。"""
    row = get_request(db, tenant_id, request_id)
    if row.status == "EXECUTED":
        return to_dict(row)
    if row.status != "APPROVED":
        raise CapacityLoadError(f"当前状态不可执行: {row.status}")

    token = request_token or f"exec-{row.id}"
    weeks = week_starts_in_range(row.week_start, row.week_end)
    hours = float(row.hours_per_week or 0)

    if row.request_type == REQUEST_INTERNAL:
        _apply_internal_transfer(db, tenant_id, actor_id, row, weeks, hours)
    elif row.request_type == REQUEST_EXTERNAL:
        _apply_outsource_cover(db, tenant_id, actor_id, row, weeks, hours)

    _refresh_conflicts(db, tenant_id, row)

    row.status = "EXECUTED"
    row.executed_at = datetime.utcnow()
    row.executed_by = actor_id
    db.flush()
    write_audit(
        db,
        tenant_id,
        actor_id,
        row.id,
        "EXECUTE",
        token,
        {"weeks": [w.isoformat() for w in weeks], "hours_per_week": hours},
    )
    return to_dict(row)


def _apply_internal_transfer(
    db: Session,
    tenant_id: int,
    actor_id: int,
    row: CapacityStaffingRequest,
    weeks: list,
    hours: float,
) -> None:
    if not row.engineer_id:
        raise CapacityLoadError("借调申请缺少工程师")
    for monday in weeks:
        upsert_allocation(
            db,
            tenant_id,
            actor_id,
            engineer_id=row.engineer_id,
            project_id=row.to_project_id,
            discipline=row.discipline,
            week_start=monday,
            planned_hours=hours,
            source=SOURCE_STAFFING,
            source_ref_id=row.id,
            is_field_trip=bool(row.is_field_trip),
            remark=f"借调生效 {row.request_no}",
        )
        if row.from_project_id:
            _release_source_hours(
                db,
                tenant_id,
                actor_id,
                engineer_id=row.engineer_id,
                project_id=row.from_project_id,
                discipline=row.discipline,
                week_start=monday,
                hours=hours,
            )
    assignment = EngineerTaskAssignment(
        tenant_id=tenant_id,
        assignment_no=f"ETA{row.request_no}",
        engineer_id=row.engineer_id,
        project_id=row.to_project_id,
        task_type=row.discipline,
        task_description=f"借调补位 {row.request_no}: {row.reason}",
        estimated_hours=hours * max(len(weeks), 1),
        planned_start_date=row.week_start,
        planned_end_date=row.week_end,
        status="IN_PROGRESS",
        priority=80,
        has_conflict=False,
    )
    db.add(assignment)
    db.flush()


def _release_source_hours(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    engineer_id: int,
    project_id: int,
    discipline: str,
    week_start: date,
    hours: float,
) -> None:
    remaining = float(hours)
    rows = (
        db.query(CapacityWeekAllocation)
        .filter(
            CapacityWeekAllocation.tenant_id == tenant_id,
            CapacityWeekAllocation.engineer_id == engineer_id,
            CapacityWeekAllocation.project_id == project_id,
            CapacityWeekAllocation.discipline == discipline,
            CapacityWeekAllocation.week_start == week_start,
            CapacityWeekAllocation.status == "ACTIVE",
            CapacityWeekAllocation.source != SOURCE_OUTSOURCE_COVER,
        )
        .order_by(CapacityWeekAllocation.id.asc())
        .all()
    )
    for src in rows:
        if remaining <= 0:
            break
        current = float(src.planned_hours or 0)
        take = min(remaining, current)
        left = max(0.0, current - take)
        src.planned_hours = Decimal(str(round(left, 2)))
        remaining -= take
    if rows:
        db.flush()
        return

    assigned = _assignment_week_hours(
        db, tenant_id, engineer_id, project_id, discipline, week_start
    )
    if assigned <= 0:
        return
    left = max(0.0, assigned - remaining)
    upsert_allocation(
        db,
        tenant_id,
        actor_id,
        engineer_id=engineer_id,
        project_id=project_id,
        discipline=discipline,
        week_start=week_start,
        planned_hours=left,
        source=SOURCE_ASSIGNMENT,
        source_ref_id=0,
        remark="借调后覆盖任务分配工时",
    )


def _assignment_week_hours(
    db: Session,
    tenant_id: int,
    engineer_id: int,
    project_id: int,
    discipline: str,
    monday: date,
) -> float:
    rows = (
        db.query(EngineerTaskAssignment)
        .filter(
            EngineerTaskAssignment.engineer_id == engineer_id,
            EngineerTaskAssignment.project_id == project_id,
            EngineerTaskAssignment.status != "CANCELLED",
            EngineerTaskAssignment.planned_start_date.isnot(None),
            EngineerTaskAssignment.planned_end_date.isnot(None),
            EngineerTaskAssignment.planned_start_date <= monday,
            EngineerTaskAssignment.planned_end_date >= monday,
        )
        .all()
    )
    total = 0.0
    for task in rows:
        if task.tenant_id and int(task.tenant_id) != int(tenant_id):
            continue
        disc = normalize_discipline(task.task_type)
        if disc and disc != discipline:
            continue
        dist = distribute_hours_across_weeks(
            float(task.estimated_hours or 0),
            task.planned_start_date,
            task.planned_end_date,
        )
        total += float(dist.get(monday, 0.0))
    return total


def _apply_outsource_cover(
    db: Session,
    tenant_id: int,
    actor_id: int,
    row: CapacityStaffingRequest,
    weeks: list,
    hours: float,
) -> None:
    cover_engineer = row.engineer_id
    if cover_engineer is None:
        conflict_eng = (
            db.query(CapacityConflictRecord)
            .filter(
                CapacityConflictRecord.tenant_id == tenant_id,
                CapacityConflictRecord.status == "OPEN",
                CapacityConflictRecord.discipline == row.discipline,
                CapacityConflictRecord.conflict_type == "WEEKLY_OVERLOAD",
            )
            .order_by(CapacityConflictRecord.excess_hours.desc())
            .first()
        )
        if conflict_eng:
            cover_engineer = conflict_eng.engineer_id
        else:
            raise CapacityLoadError("外部外包未指定工程师且无匹配的超负荷工程师")
    for monday in weeks:
        upsert_allocation(
            db,
            tenant_id,
            actor_id,
            engineer_id=cover_engineer,
            project_id=row.to_project_id,
            discipline=row.discipline,
            week_start=monday,
            planned_hours=hours,
            source=SOURCE_OUTSOURCE_COVER,
            source_ref_id=row.id,
            is_field_trip=False,
            remark=f"外包补位 {row.request_no} / {row.vendor_name or ''}",
        )
    row.engineer_id = cover_engineer


def _refresh_conflicts(
    db: Session, tenant_id: int, row: CapacityStaffingRequest
) -> None:
    from app.services.capacity_load_loop.conflicts import detect_conflicts

    span = len(week_starts_in_range(row.week_start, row.week_end)) or 4
    detect_conflicts(
        db,
        tenant_id,
        weeks=clamp_weeks(span),
        anchor=row.week_start,
        persist=True,
    )
    if not row.conflict_id:
        return
    conflict = (
        db.query(CapacityConflictRecord)
        .filter(
            CapacityConflictRecord.tenant_id == tenant_id,
            CapacityConflictRecord.id == row.conflict_id,
        )
        .first()
    )
    if not conflict:
        return
    still_open = (
        db.query(CapacityConflictRecord)
        .filter(
            CapacityConflictRecord.tenant_id == tenant_id,
            CapacityConflictRecord.status == "OPEN",
            CapacityConflictRecord.engineer_id == conflict.engineer_id,
            CapacityConflictRecord.conflict_type == conflict.conflict_type,
            CapacityConflictRecord.week_start == conflict.week_start,
        )
        .first()
    )
    if still_open is None:
        conflict.status = "MITIGATED"
        conflict.staffing_request_id = row.id
    elif still_open.id != conflict.id:
        conflict.staffing_request_id = row.id
    db.flush()
