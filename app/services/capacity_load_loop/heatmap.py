# -*- coding: utf-8 -*-
"""多专业周负荷热力图计算。

数据源优先级：
1. ecl_week_allocations（ACTIVE）— 本闭环写入的计划投入 / 外包补位
2. EngineerTaskAssignment（非 CANCELLED）— 既有任务分配摊周
3. EngineerCapacity.available_hours_per_week / ecl_weekly_availability — 可用工时
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.capacity_load_loop import (
    CapacityDisciplineProfile,
    CapacityWeekAllocation,
    CapacityWeeklyAvailability,
)
from app.models.engineer_capacity import EngineerCapacity, EngineerTaskAssignment
from app.models.user import User
from app.services.capacity_load_loop.constants import (
    DEFAULT_WEEKLY_HOURS,
    DISCIPLINES,
    DISCIPLINE_LABELS,
    FIELD_DISCIPLINES,
    SOURCE_OUTSOURCE_COVER,
    load_metrics,
    normalize_discipline,
)

from app.services.capacity_load_loop.heatmap_write import (
    sync_availability as sync_availability,
    upsert_allocation as upsert_allocation,
    upsert_discipline_profile as upsert_discipline_profile,
)
from app.services.capacity_load_loop.weeks import (
    clamp_weeks,
    default_horizon,
    distribute_hours_across_weeks,
    week_starts_in_range,
)


def _f(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _infer_discipline_from_capacity(cap: Optional[EngineerCapacity]) -> Optional[str]:
    if not cap:
        return None
    raw = cap.specialty_areas or cap.skill_tags
    if not raw:
        return None
    try:
        items = json.loads(raw) if isinstance(raw, str) and raw.strip().startswith("[") else [raw]
    except (json.JSONDecodeError, TypeError):
        items = [str(raw)]
    for item in items:
        disc = normalize_discipline(str(item))
        if disc:
            return disc
    return None


def _load_profiles(
    db: Session, tenant_id: int, department_id: Optional[int] = None
) -> Dict[int, CapacityDisciplineProfile]:
    q = db.query(CapacityDisciplineProfile).filter(
        CapacityDisciplineProfile.tenant_id == tenant_id,
        CapacityDisciplineProfile.is_active.is_(True),
    )
    if department_id:
        q = q.filter(CapacityDisciplineProfile.department_id == department_id)
    return {p.engineer_id: p for p in q.all()}


def _load_capacities(db: Session, tenant_id: int) -> Dict[int, EngineerCapacity]:
    rows = (
        db.query(EngineerCapacity)
        .filter(
            (EngineerCapacity.tenant_id == tenant_id) | (EngineerCapacity.tenant_id.is_(None))
        )
        .all()
    )
    return {r.engineer_id: r for r in rows}


def _availability_map(
    db: Session,
    tenant_id: int,
    engineer_ids: Iterable[int],
    weeks: List[date],
) -> Dict[tuple, float]:
    """(engineer_id, week_start) → available_hours"""
    ids = list(engineer_ids)
    if not ids or not weeks:
        return {}
    rows = (
        db.query(CapacityWeeklyAvailability)
        .filter(
            CapacityWeeklyAvailability.tenant_id == tenant_id,
            CapacityWeeklyAvailability.engineer_id.in_(ids),
            CapacityWeeklyAvailability.week_start.in_(weeks),
        )
        .all()
    )
    return {(r.engineer_id, r.week_start): _f(r.available_hours, DEFAULT_WEEKLY_HOURS) for r in rows}


def _collect_allocations(
    db: Session,
    tenant_id: int,
    weeks: List[date],
    *,
    discipline: Optional[str] = None,
    project_id: Optional[int] = None,
    engineer_ids: Optional[Set[int]] = None,
) -> List[CapacityWeekAllocation]:
    q = db.query(CapacityWeekAllocation).filter(
        CapacityWeekAllocation.tenant_id == tenant_id,
        CapacityWeekAllocation.status == "ACTIVE",
        CapacityWeekAllocation.week_start.in_(weeks),
    )
    if discipline:
        q = q.filter(CapacityWeekAllocation.discipline == discipline)
    if project_id:
        q = q.filter(CapacityWeekAllocation.project_id == project_id)
    if engineer_ids is not None:
        if not engineer_ids:
            return []
        q = q.filter(CapacityWeekAllocation.engineer_id.in_(list(engineer_ids)))
    return q.all()


def _allocation_override_keys(
    db: Session,
    tenant_id: int,
    weeks: List[date],
    *,
    engineer_ids: Optional[Set[int]] = None,
) -> Set[tuple]:
    """ACTIVE/RELEASED 分配会覆盖同工程师同项目同周的任务摊销，避免释放后任务工时回流。"""
    q = db.query(
        CapacityWeekAllocation.engineer_id,
        CapacityWeekAllocation.project_id,
        CapacityWeekAllocation.week_start,
    ).filter(
        CapacityWeekAllocation.tenant_id == tenant_id,
        CapacityWeekAllocation.status.in_(("ACTIVE", "RELEASED")),
        CapacityWeekAllocation.week_start.in_(weeks),
        CapacityWeekAllocation.source != SOURCE_OUTSOURCE_COVER,
    )
    if engineer_ids is not None:
        if not engineer_ids:
            return set()
        q = q.filter(CapacityWeekAllocation.engineer_id.in_(list(engineer_ids)))
    return {(eid, pid, week) for eid, pid, week in q.all()}


def _collect_assignments(
    db: Session,
    tenant_id: int,
    range_start: date,
    range_end: date,
    *,
    project_id: Optional[int] = None,
    engineer_ids: Optional[Set[int]] = None,
) -> List[EngineerTaskAssignment]:
    q = db.query(EngineerTaskAssignment).filter(
        EngineerTaskAssignment.status != "CANCELLED",
        EngineerTaskAssignment.planned_start_date.isnot(None),
        EngineerTaskAssignment.planned_end_date.isnot(None),
        EngineerTaskAssignment.planned_start_date <= range_end,
        EngineerTaskAssignment.planned_end_date >= range_start,
    )
    # tenant 可空：兼容历史数据
    q = q.filter(
        (EngineerTaskAssignment.tenant_id == tenant_id)
        | (EngineerTaskAssignment.tenant_id.is_(None))
    )
    if project_id:
        q = q.filter(EngineerTaskAssignment.project_id == project_id)
    if engineer_ids is not None:
        if not engineer_ids:
            return []
        q = q.filter(EngineerTaskAssignment.engineer_id.in_(list(engineer_ids)))
    return q.all()


def _build_engineer_catalog(
    db: Session,
    tenant_id: int,
    *,
    department_id: Optional[int] = None,
    discipline: Optional[str] = None,
) -> Dict[int, Dict[str, Any]]:
    """engineer_id → meta（name/dept/discipline）。"""
    profiles = _load_profiles(db, tenant_id, department_id=department_id)
    capacities = _load_capacities(db, tenant_id)
    catalog: Dict[int, Dict[str, Any]] = {}

    engineer_ids = set(profiles.keys()) | set(capacities.keys())
    users = {
        u.id: u
        for u in db.query(User)
        .filter(User.id.in_(list(engineer_ids) or [-1]), User.is_active.is_(True))
        .all()
    }

    for eid in engineer_ids:
        user = users.get(eid)
        if not user:
            continue
        if user.tenant_id and int(user.tenant_id) != int(tenant_id):
            continue
        profile = profiles.get(eid)
        cap = capacities.get(eid)
        disc = None
        if profile:
            disc = normalize_discipline(profile.primary_discipline)
        if not disc:
            disc = _infer_discipline_from_capacity(cap)
        if discipline and disc != discipline:
            continue
        if department_id and profile and profile.department_id and profile.department_id != department_id:
            continue
        if department_id and cap and cap.department_id and cap.department_id != department_id:
            if not profile:
                continue
        catalog[eid] = {
            "engineer_id": eid,
            "engineer_name": (user.real_name or user.username or f"U{eid}"),
            "department_id": (
                (profile.department_id if profile else None)
                or (cap.department_id if cap else None)
            ),
            "discipline": disc or "MECHANICAL",
            "base_weekly_hours": _f(
                cap.available_hours_per_week if cap else None, DEFAULT_WEEKLY_HOURS
            ),
        }
    return catalog


def build_heatmap(
    db: Session,
    tenant_id: int,
    *,
    weeks: int = 8,
    anchor: Optional[date] = None,
    discipline: Optional[str] = None,
    department_id: Optional[int] = None,
    project_id: Optional[int] = None,
) -> Dict[str, Any]:
    """构建 4–12 周多专业负荷热力图。"""
    n = clamp_weeks(weeks)
    range_start, range_end = default_horizon(anchor, n)
    week_list = week_starts_in_range(range_start, range_end)
    disc_filter = normalize_discipline(discipline) if discipline else None

    catalog = _build_engineer_catalog(
        db, tenant_id, department_id=department_id, discipline=disc_filter
    )
    engineer_ids = set(catalog.keys())

    # 若按项目筛选，补充该项目分配涉及的工程师
    if project_id:
        extra_allocs = _collect_allocations(
            db, tenant_id, week_list, project_id=project_id, discipline=disc_filter
        )
        for a in extra_allocs:
            engineer_ids.add(a.engineer_id)
        extra_assigns = _collect_assignments(
            db, tenant_id, range_start, range_end, project_id=project_id
        )
        for a in extra_assigns:
            engineer_ids.add(a.engineer_id)
        # 刷新 catalog 缺失工程师
        missing = engineer_ids - set(catalog.keys())
        if missing:
            more = _build_engineer_catalog(db, tenant_id)
            for eid in missing:
                if eid in more:
                    if disc_filter and more[eid]["discipline"] != disc_filter:
                        continue
                    catalog[eid] = more[eid]
        engineer_ids = set(catalog.keys())

    avail = _availability_map(db, tenant_id, engineer_ids, week_list)
    alloc_rows = _collect_allocations(
        db,
        tenant_id,
        week_list,
        discipline=disc_filter,
        project_id=project_id,
        engineer_ids=engineer_ids,
    )
    assign_rows = _collect_assignments(
        db,
        tenant_id,
        range_start,
        range_end,
        project_id=project_id,
        engineer_ids=engineer_ids,
    )

    # planned[engineer][week] = hours；cover 外包补位单独扣减
    planned: Dict[int, Dict[date, float]] = defaultdict(lambda: defaultdict(float))
    cover: Dict[int, Dict[date, float]] = defaultdict(lambda: defaultdict(float))
    by_project: Dict[int, Dict[date, Dict[int, float]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(float))
    )
    field_flags: Dict[int, Dict[date, Set[int]]] = defaultdict(lambda: defaultdict(set))

    for row in alloc_rows:
        hours = _f(row.planned_hours)
        if row.source == SOURCE_OUTSOURCE_COVER:
            cover[row.engineer_id][row.week_start] += hours
            continue
        planned[row.engineer_id][row.week_start] += hours
        by_project[row.engineer_id][row.week_start][row.project_id] += hours
        if row.is_field_trip or row.discipline in FIELD_DISCIPLINES:
            field_flags[row.engineer_id][row.week_start].add(row.project_id)

    # 任务分配摊周：同工程师同项目同周已有计划分配（含已释放）时不再叠加
    alloc_keys = _allocation_override_keys(
        db, tenant_id, week_list, engineer_ids=engineer_ids
    )
    for task in assign_rows:
        disc = normalize_discipline(task.task_type) or catalog.get(task.engineer_id, {}).get(
            "discipline"
        )
        if disc_filter and disc != disc_filter:
            continue
        if task.engineer_id not in catalog:
            continue
        dist = distribute_hours_across_weeks(
            _f(task.estimated_hours),
            task.planned_start_date,
            task.planned_end_date,
        )
        is_field = (disc in FIELD_DISCIPLINES) or (
            "调试" in (task.task_type or "") or "现场" in (task.task_type or "")
        )
        for monday, hours in dist.items():
            if monday not in week_list:
                continue
            key = (task.engineer_id, task.project_id, monday)
            if key in alloc_keys:
                continue
            planned[task.engineer_id][monday] += hours
            by_project[task.engineer_id][monday][task.project_id] += hours
            if is_field:
                field_flags[task.engineer_id][monday].add(task.project_id)

    cells: List[Dict[str, Any]] = []
    engineer_rows: List[Dict[str, Any]] = []
    discipline_agg: Dict[str, Dict[date, Dict[str, float]]] = {
        d: {w: {"available": 0.0, "planned": 0.0} for w in week_list} for d in DISCIPLINES
    }
    bottlenecks: List[Dict[str, Any]] = []

    for eid, meta in sorted(catalog.items(), key=lambda x: x[1]["engineer_name"]):
        disc = meta["discipline"]
        week_cells = []
        for monday in week_list:
            available = avail.get(
                (eid, monday), meta["base_weekly_hours"] or DEFAULT_WEEKLY_HOURS
            )
            planned_h = max(0.0, planned[eid][monday] - cover[eid][monday])
            rate, level = load_metrics(planned_h, available)
            cell = {
                "week_start": monday.isoformat(),
                "available_hours": round(available, 2),
                "planned_hours": round(planned_h, 2),
                "load_rate": rate,
                "load_level": level,
                "projects": [
                    {"project_id": pid, "hours": round(h, 2)}
                    for pid, h in sorted(by_project[eid][monday].items())
                ],
                "field_project_ids": sorted(field_flags[eid][monday]),
            }
            week_cells.append(cell)
            cells.append(
                {
                    "engineer_id": eid,
                    "engineer_name": meta["engineer_name"],
                    "discipline": disc,
                    **cell,
                }
            )
            if disc in discipline_agg:
                discipline_agg[disc][monday]["available"] += available
                discipline_agg[disc][monday]["planned"] += planned_h
        engineer_rows.append(
            {
                **meta,
                "discipline_label": DISCIPLINE_LABELS.get(disc, disc),
                "weeks": week_cells,
                "max_load_rate": max((c["load_rate"] for c in week_cells), default=0.0),
                "red_weeks": sum(1 for c in week_cells if c["load_level"] == "RED"),
            }
        )

    discipline_rows = []
    for disc in DISCIPLINES:
        if disc_filter and disc != disc_filter:
            continue
        week_stats = []
        for monday in week_list:
            agg = discipline_agg[disc][monday]
            available = agg["available"]
            planned_h = agg["planned"]
            rate, level = load_metrics(planned_h, available)
            week_stats.append(
                {
                    "week_start": monday.isoformat(),
                    "available_hours": round(available, 2),
                    "planned_hours": round(planned_h, 2),
                    "load_rate": rate,
                    "load_level": level,
                    "headcount": sum(
                        1 for e in engineer_rows if e["discipline"] == disc
                    ),
                }
            )
            if level == "RED":
                bottlenecks.append(
                    {
                        "discipline": disc,
                        "discipline_label": DISCIPLINE_LABELS[disc],
                        "week_start": monday.isoformat(),
                        "load_rate": rate,
                        "excess_hours": round(planned_h - available, 2),
                    }
                )
        discipline_rows.append(
            {
                "discipline": disc,
                "discipline_label": DISCIPLINE_LABELS[disc],
                "weeks": week_stats,
                "max_load_rate": max((w["load_rate"] for w in week_stats), default=0.0),
            }
        )

    bottlenecks.sort(key=lambda x: (-x["load_rate"], x["week_start"]))
    return {
        "range_start": range_start.isoformat(),
        "range_end": range_end.isoformat(),
        "weeks": [w.isoformat() for w in week_list],
        "thresholds": {"green_max": 0.85, "yellow_max": 1.0},
        "engineers": engineer_rows,
        "disciplines": discipline_rows,
        "cells": cells,
        "bottlenecks": bottlenecks[:20],
        "filters": {
            "discipline": disc_filter,
            "department_id": department_id,
            "project_id": project_id,
            "weeks": n,
        },
    }

