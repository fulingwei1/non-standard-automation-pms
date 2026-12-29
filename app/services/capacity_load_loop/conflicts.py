# -*- coding: utf-8 -*-
"""跨项目档期冲突检测。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.capacity_load_loop import CapacityConflictRecord
from app.services.capacity_load_loop.constants import (
    CONFLICT_OVERLOAD,
    CONFLICT_SCHEDULE,
)
from app.services.capacity_load_loop.heatmap import build_heatmap
from app.services.capacity_load_loop.weeks import clamp_weeks


def _new_conflict_no() -> str:
    return f"ECC{datetime.utcnow().strftime('%Y%m%d%H%M%S')}{uuid4().hex[:4].upper()}"


def detect_conflicts(
    db: Session,
    tenant_id: int,
    *,
    weeks: int = 8,
    anchor: Optional[date] = None,
    discipline: Optional[str] = None,
    department_id: Optional[int] = None,
    project_id: Optional[int] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """
    检测两类冲突：
    1. SCHEDULE_OVERLAP：同一工程师同一周被多个项目现场调试/出差同时排入
    2. WEEKLY_OVERLOAD：周计划工时超过可用上限
    """
    heatmap = build_heatmap(
        db,
        tenant_id,
        weeks=clamp_weeks(weeks),
        anchor=anchor,
        discipline=discipline,
        department_id=department_id,
        project_id=project_id,
    )
    items: List[Dict[str, Any]] = []

    for eng in heatmap["engineers"]:
        eid = eng["engineer_id"]
        for cell in eng["weeks"]:
            week_start = cell["week_start"]
            field_pids = cell.get("field_project_ids") or []
            if len(field_pids) >= 2:
                items.append(
                    {
                        "conflict_type": CONFLICT_SCHEDULE,
                        "engineer_id": eid,
                        "engineer_name": eng["engineer_name"],
                        "discipline": eng["discipline"],
                        "week_start": week_start,
                        "overlap_start": week_start,
                        "overlap_end": week_start,
                        "excess_hours": 0.0,
                        "project_ids": field_pids,
                        "detail": {
                            "message": "同一周被多个项目排入现场调试/出差",
                            "projects": cell.get("projects") or [],
                        },
                    }
                )
            if cell["load_level"] == "RED":
                excess = round(cell["planned_hours"] - cell["available_hours"], 2)
                items.append(
                    {
                        "conflict_type": CONFLICT_OVERLOAD,
                        "engineer_id": eid,
                        "engineer_name": eng["engineer_name"],
                        "discipline": eng["discipline"],
                        "week_start": week_start,
                        "overlap_start": week_start,
                        "overlap_end": week_start,
                        "excess_hours": excess,
                        "project_ids": [p["project_id"] for p in (cell.get("projects") or [])],
                        "detail": {
                            "message": "周计划工时超过可用上限",
                            "available_hours": cell["available_hours"],
                            "planned_hours": cell["planned_hours"],
                            "load_rate": cell["load_rate"],
                            "projects": cell.get("projects") or [],
                        },
                    }
                )

    persisted: List[Dict[str, Any]] = []
    if persist:
        # 仅关闭本次检测范围内的 OPEN 记录，避免筛选检测误伤其他专业/周次
        range_start = date.fromisoformat(heatmap["range_start"])
        range_end = date.fromisoformat(heatmap["range_end"])
        scope_engineers = {eng["engineer_id"] for eng in heatmap["engineers"]}
        open_q = db.query(CapacityConflictRecord).filter(
            CapacityConflictRecord.tenant_id == tenant_id,
            CapacityConflictRecord.status == "OPEN",
            CapacityConflictRecord.week_start >= range_start,
            CapacityConflictRecord.week_start <= range_end,
        )
        if scope_engineers:
            open_q = open_q.filter(
                CapacityConflictRecord.engineer_id.in_(list(scope_engineers))
            )
        else:
            open_q = open_q.filter(CapacityConflictRecord.id == -1)
        if discipline:
            open_q = open_q.filter(CapacityConflictRecord.discipline == discipline)
        open_rows = open_q.all()
        for row in open_rows:
            if project_id and not _conflict_covers_project(row, project_id):
                continue
            row.status = "IGNORED"
        db.flush()

        for item in items:
            row = CapacityConflictRecord(
                tenant_id=tenant_id,
                conflict_no=_new_conflict_no(),
                conflict_type=item["conflict_type"],
                engineer_id=item["engineer_id"],
                discipline=item.get("discipline"),
                week_start=date.fromisoformat(item["week_start"]),
                overlap_start=date.fromisoformat(item["overlap_start"]),
                overlap_end=date.fromisoformat(item["overlap_end"]),
                excess_hours=item["excess_hours"],
                project_ids=json.dumps(item["project_ids"], ensure_ascii=False),
                detail_json=json.dumps(item["detail"], ensure_ascii=False),
                status="OPEN",
            )
            db.add(row)
            db.flush()
            persisted.append(_conflict_to_dict(row, item.get("engineer_name")))
        db.flush()
    else:
        persisted = items

    summary = {
        "total": len(items),
        "schedule_overlap": sum(1 for i in items if i["conflict_type"] == CONFLICT_SCHEDULE),
        "weekly_overload": sum(1 for i in items if i["conflict_type"] == CONFLICT_OVERLOAD),
        "by_discipline": _count_by(items, "discipline"),
    }
    return {
        "summary": summary,
        "items": persisted,
        "heatmap_range": {
            "range_start": heatmap["range_start"],
            "range_end": heatmap["range_end"],
        },
    }


def list_open_conflicts(
    db: Session,
    tenant_id: int,
    *,
    engineer_id: Optional[int] = None,
    discipline: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    q = db.query(CapacityConflictRecord).filter(
        CapacityConflictRecord.tenant_id == tenant_id,
        CapacityConflictRecord.status == "OPEN",
    )
    if engineer_id:
        q = q.filter(CapacityConflictRecord.engineer_id == engineer_id)
    if discipline:
        q = q.filter(CapacityConflictRecord.discipline == discipline)
    rows = q.order_by(CapacityConflictRecord.excess_hours.desc()).limit(limit).all()
    return [_conflict_to_dict(r) for r in rows]


def _conflict_to_dict(
    row: CapacityConflictRecord, engineer_name: Optional[str] = None
) -> Dict[str, Any]:
    try:
        project_ids = json.loads(row.project_ids or "[]")
    except (json.JSONDecodeError, TypeError):
        project_ids = []
    try:
        detail = json.loads(row.detail_json or "{}")
    except (json.JSONDecodeError, TypeError):
        detail = {}
    return {
        "id": row.id,
        "conflict_no": row.conflict_no,
        "conflict_type": row.conflict_type,
        "engineer_id": row.engineer_id,
        "engineer_name": engineer_name,
        "discipline": row.discipline,
        "week_start": row.week_start.isoformat() if row.week_start else None,
        "overlap_start": row.overlap_start.isoformat() if row.overlap_start else None,
        "overlap_end": row.overlap_end.isoformat() if row.overlap_end else None,
        "excess_hours": float(row.excess_hours or 0),
        "project_ids": project_ids,
        "detail": detail,
        "status": row.status,
        "staffing_request_id": row.staffing_request_id,
    }


def _conflict_covers_project(row: CapacityConflictRecord, project_id: int) -> bool:
    try:
        project_ids = json.loads(row.project_ids or "[]")
    except (json.JSONDecodeError, TypeError):
        return False
    return int(project_id) in {int(pid) for pid in project_ids}


def _count_by(items: List[Dict[str, Any]], key: str) -> Dict[str, int]:
    counter: Dict[str, int] = defaultdict(int)
    for item in items:
        counter[str(item.get(key) or "UNKNOWN")] += 1
    return dict(counter)
