# -*- coding: utf-8 -*-
"""机加进度超期预警纯函数。"""

from __future__ import annotations

from datetime import date
from typing import Optional

from app.services.outsourcing_iqc import constants as C


def stage_index(stage_code: str) -> int:
    """工序在流水线中的序号，未知返回 -1。"""
    try:
        return C.MACHINING_STAGES.index(stage_code)
    except ValueError:
        return -1


def next_stage(current: str) -> Optional[str]:
    """下一工序；已到终点返回 None。"""
    idx = stage_index(current)
    if idx < 0 or idx >= len(C.MACHINING_STAGES) - 1:
        return None
    return C.MACHINING_STAGES[idx + 1]


def compute_alert_level(
    *,
    current_stage: str,
    promised_date: date,
    today: Optional[date] = None,
) -> str:
    """距交期不足 3 天未进精加/表处 → YELLOW；已超期未入库 → RED。"""
    today = today or date.today()
    if current_stage == C.STAGE_RECEIVED:
        return C.ALERT_NONE

    if promised_date < today:
        return C.ALERT_RED

    days_left = (promised_date - today).days
    finish_idx = stage_index(C.STAGE_FINISH)
    cur_idx = stage_index(current_stage)
    # 未进精加/表处：当前仍在精加之前
    not_reached_finish = cur_idx >= 0 and cur_idx < finish_idx
    if days_left <= C.YELLOW_DAYS_THRESHOLD and not_reached_finish:
        return C.ALERT_YELLOW
    return C.ALERT_NONE


def is_valid_advance(current: str, target: str) -> bool:
    """仅允许前进到下一节点（或保持）。"""
    if current == target:
        return True
    expected = next_stage(current)
    return expected == target
