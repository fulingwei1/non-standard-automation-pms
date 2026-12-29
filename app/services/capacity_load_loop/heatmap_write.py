# -*- coding: utf-8 -*-
"""产能负荷闭环的可用工时、周分配与专业画像写入。"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from app.common.date_range import get_week_range
from app.models.capacity_load_loop import (
    CapacityDisciplineProfile,
    CapacityWeekAllocation,
    CapacityWeeklyAvailability,
)
from app.models.project import Project
from app.services.capacity_load_loop.constants import (
    DEFAULT_WEEKLY_HOURS,
    normalize_discipline,
)
from app.services.capacity_load_loop.errors import CapacityLoadError


def sync_availability(
    db: Session,
    tenant_id: int,
    actor_id: int,
    engineer_id: int,
    week_start: date,
    *,
    base_hours: float = DEFAULT_WEEKLY_HOURS,
    leave_hours: float = 0.0,
    non_project_hours: float = 0.0,
    remark: Optional[str] = None,
) -> CapacityWeeklyAvailability:
    monday, _ = get_week_range(week_start)
    available = max(0.0, float(base_hours) - float(leave_hours) - float(non_project_hours))
    row = (
        db.query(CapacityWeeklyAvailability)
        .filter(
            CapacityWeeklyAvailability.tenant_id == tenant_id,
            CapacityWeeklyAvailability.engineer_id == engineer_id,
            CapacityWeeklyAvailability.week_start == monday,
        )
        .first()
    )
    if row is None:
        row = CapacityWeeklyAvailability(
            tenant_id=tenant_id,
            engineer_id=engineer_id,
            week_start=monday,
            created_by=actor_id,
        )
        db.add(row)
    row.base_hours = Decimal(str(round(base_hours, 2)))
    row.leave_hours = Decimal(str(round(leave_hours, 2)))
    row.non_project_hours = Decimal(str(round(non_project_hours, 2)))
    row.available_hours = Decimal(str(round(available, 2)))
    row.remark = remark
    db.flush()
    return row


def upsert_allocation(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    engineer_id: int,
    project_id: int,
    discipline: str,
    week_start: date,
    planned_hours: float,
    source: str = "MANUAL",
    source_ref_id: Optional[int] = None,
    is_field_trip: bool = False,
    remark: Optional[str] = None,
) -> CapacityWeekAllocation:
    disc = normalize_discipline(discipline)
    if not disc:
        raise CapacityLoadError(f"无效专业: {discipline}")
    monday, _ = get_week_range(week_start)
    ref_id = int(source_ref_id or 0)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise CapacityLoadError("项目不存在或不属于当前租户", 404)

    row = (
        db.query(CapacityWeekAllocation)
        .filter(
            CapacityWeekAllocation.tenant_id == tenant_id,
            CapacityWeekAllocation.engineer_id == engineer_id,
            CapacityWeekAllocation.project_id == project_id,
            CapacityWeekAllocation.discipline == disc,
            CapacityWeekAllocation.week_start == monday,
            CapacityWeekAllocation.source == source,
            CapacityWeekAllocation.source_ref_id == ref_id,
        )
        .first()
    )
    if row is None:
        row = CapacityWeekAllocation(
            tenant_id=tenant_id,
            engineer_id=engineer_id,
            project_id=project_id,
            discipline=disc,
            week_start=monday,
            source=source,
            created_by=actor_id,
        )
        db.add(row)
    row.planned_hours = Decimal(str(round(float(planned_hours), 2)))
    row.source_ref_id = ref_id
    row.is_field_trip = bool(is_field_trip)
    row.status = "ACTIVE"
    row.remark = remark
    db.flush()
    return row


def upsert_discipline_profile(
    db: Session,
    tenant_id: int,
    engineer_id: int,
    primary_discipline: str,
    *,
    department_id: Optional[int] = None,
    secondary_disciplines: Optional[List[str]] = None,
) -> CapacityDisciplineProfile:
    disc = normalize_discipline(primary_discipline)
    if not disc:
        raise CapacityLoadError(f"无效专业: {primary_discipline}")
    row = (
        db.query(CapacityDisciplineProfile)
        .filter(
            CapacityDisciplineProfile.tenant_id == tenant_id,
            CapacityDisciplineProfile.engineer_id == engineer_id,
        )
        .first()
    )
    if row is None:
        row = CapacityDisciplineProfile(
            tenant_id=tenant_id,
            engineer_id=engineer_id,
            primary_discipline=disc,
        )
        db.add(row)
    row.primary_discipline = disc
    row.department_id = department_id
    if secondary_disciplines is not None:
        cleaned = [normalize_discipline(d) for d in secondary_disciplines]
        row.secondary_disciplines = json.dumps(
            [d for d in cleaned if d], ensure_ascii=False
        )
    row.is_active = True
    db.flush()
    return row
