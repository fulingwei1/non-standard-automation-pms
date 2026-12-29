# -*- coding: utf-8 -*-
"""新项目 / 排程变更产能 What-If 模拟（不落库）。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.services.capacity_load_loop.constants import (
    DISCIPLINE_LABELS,
    normalize_discipline,
)
from app.services.capacity_load_loop.errors import CapacityLoadError
from app.services.capacity_load_loop.heatmap import build_heatmap
from app.services.capacity_load_loop.weeks import (
    clamp_weeks,
    distribute_hours_across_weeks,
    week_starts_in_range,
)


def simulate_project_intake(
    db: Session,
    tenant_id: int,
    *,
    discipline_hours: List[Dict[str, Any]],
    start_week: date,
    end_week: date,
    weeks: int = 8,
    department_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    输入拟承接项目各专业预计工时与起止周次，模拟并入后团队负荷变化。

    discipline_hours 示例:
      [{"discipline": "ELECTRICAL", "total_hours": 160},
       {"discipline": "COMMISSIONING", "hours_per_week": 20}]
    """
    if end_week < start_week:
        raise CapacityLoadError("结束周次不能早于开始周次")

    horizon_weeks = clamp_weeks(weeks)
    baseline = build_heatmap(
        db,
        tenant_id,
        weeks=horizon_weeks,
        anchor=start_week,
        department_id=department_id,
    )

    added: Dict[str, Dict[str, float]] = {}
    for item in discipline_hours:
        disc = normalize_discipline(item.get("discipline"))
        if not disc:
            raise CapacityLoadError(f"无效专业: {item.get('discipline')}")
        if item.get("hours_per_week") is not None:
            for monday in week_starts_in_range(start_week, end_week):
                added.setdefault(disc, {})
                key = monday.isoformat()
                added[disc][key] = added[disc].get(key, 0.0) + float(item["hours_per_week"])
        else:
            total = float(item.get("total_hours") or 0)
            dist = distribute_hours_across_weeks(total, start_week, end_week)
            for monday, hours in dist.items():
                added.setdefault(disc, {})
                key = monday.isoformat()
                added[disc][key] = added[disc].get(key, 0.0) + hours

    simulated_disciplines = []
    breaches: List[Dict[str, Any]] = []

    baseline_by_disc = {d["discipline"]: d for d in baseline["disciplines"]}
    all_discs = sorted(set(baseline_by_disc.keys()) | set(added.keys()))

    for disc in all_discs:
        base = baseline_by_disc.get(disc)
        week_rows = []
        for week_iso in baseline["weeks"]:
            if base:
                base_week = next(
                    (w for w in base["weeks"] if w["week_start"] == week_iso),
                    None,
                )
            else:
                base_week = None
            available = float(base_week["available_hours"]) if base_week else 0.0
            before = float(base_week["planned_hours"]) if base_week else 0.0
            delta = float(added.get(disc, {}).get(week_iso, 0.0))
            after = before + delta
            rate_before = round(before / available, 4) if available > 0 else 0.0
            rate_after = round(after / available, 4) if available > 0 else (1.01 if after > 0 else 0.0)
            level_before = (
                "RED" if rate_before > 1 else ("YELLOW" if rate_before >= 0.85 else "GREEN")
            )
            level_after = (
                "RED" if rate_after > 1 else ("YELLOW" if rate_after >= 0.85 else "GREEN")
            )
            row = {
                "week_start": week_iso,
                "available_hours": round(available, 2),
                "planned_before": round(before, 2),
                "added_hours": round(delta, 2),
                "planned_after": round(after, 2),
                "load_rate_before": rate_before,
                "load_rate_after": rate_after,
                "load_level_before": level_before,
                "load_level_after": level_after,
                "breaches_100": level_after == "RED" and available > 0,
            }
            week_rows.append(row)
            if row["breaches_100"] and delta > 0:
                breaches.append(
                    {
                        "discipline": disc,
                        "discipline_label": DISCIPLINE_LABELS.get(disc, disc),
                        "week_start": week_iso,
                        "load_rate_after": rate_after,
                        "excess_hours": round(after - available, 2),
                        "added_hours": round(delta, 2),
                    }
                )
        simulated_disciplines.append(
            {
                "discipline": disc,
                "discipline_label": DISCIPLINE_LABELS.get(disc, disc),
                "weeks": week_rows,
                "max_load_rate_after": max(
                    (w["load_rate_after"] for w in week_rows), default=0.0
                ),
            }
        )

    breaches.sort(key=lambda x: (-x["load_rate_after"], x["week_start"]))
    return {
        "baseline_range": {
            "range_start": baseline["range_start"],
            "range_end": baseline["range_end"],
            "weeks": baseline["weeks"],
        },
        "scenario": {
            "start_week": start_week.isoformat(),
            "end_week": end_week.isoformat(),
            "discipline_hours": [
                {
                    "discipline": normalize_discipline(i.get("discipline")),
                    "total_hours": i.get("total_hours"),
                    "hours_per_week": i.get("hours_per_week"),
                }
                for i in discipline_hours
            ],
        },
        "disciplines": simulated_disciplines,
        "breaches": breaches,
        "can_accept_without_breach": len(breaches) == 0,
        "summary": {
            "breach_count": len(breaches),
            "disciplines_at_risk": sorted({b["discipline"] for b in breaches}),
        },
    }
