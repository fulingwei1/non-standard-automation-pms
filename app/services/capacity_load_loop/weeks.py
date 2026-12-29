# -*- coding: utf-8 -*-
"""周次工具。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from app.common.date_range import get_week_range


def week_starts_in_range(start: date, end: date) -> List[date]:
    """返回 [start, end] 覆盖的所有周一列表。"""
    if end < start:
        return []
    first_monday, _ = get_week_range(start)
    weeks: List[date] = []
    cursor = first_monday
    while cursor <= end:
        weeks.append(cursor)
        cursor += timedelta(days=7)
    return weeks


def clamp_weeks(weeks: int, min_w: int = 4, max_w: int = 12) -> int:
    return max(min_w, min(max_w, int(weeks)))


def default_horizon(anchor: Optional[date] = None, weeks: int = 8) -> Tuple[date, date]:
    """默认展望区间：从本周一起共 N 周。"""
    n = clamp_weeks(weeks)
    base = anchor or date.today()
    monday, _ = get_week_range(base)
    end = monday + timedelta(days=7 * n - 1)
    return monday, end


def overlap_days(a_start: date, a_end: date, b_start: date, b_end: date) -> int:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if end < start:
        return 0
    return (end - start).days + 1


def distribute_hours_across_weeks(
    total_hours: float,
    plan_start: date,
    plan_end: date,
) -> Dict[date, float]:
    """将总工时按工作日比例摊到各周。"""
    if total_hours <= 0 or plan_end < plan_start:
        return {}
    weeks = week_starts_in_range(plan_start, plan_end)
    if not weeks:
        return {}
    weights: Dict[date, int] = {}
    for monday in weeks:
        week_end = monday + timedelta(days=6)
        weights[monday] = overlap_days(plan_start, plan_end, monday, week_end)
    total_weight = sum(weights.values()) or 1
    return {
        monday: round(total_hours * (w / total_weight), 2)
        for monday, w in weights.items()
        if w > 0
    }
