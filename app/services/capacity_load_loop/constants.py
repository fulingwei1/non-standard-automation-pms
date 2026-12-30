# -*- coding: utf-8 -*-
"""产能负荷闭环常量。"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

# 非标核心六大专业
DISCIPLINES: Tuple[str, ...] = (
    "MECHANICAL",
    "ELECTRICAL",
    "SOFTWARE_PLC",
    "VISION",
    "ASSEMBLY",
    "COMMISSIONING",
)

DISCIPLINE_LABELS: Dict[str, str] = {
    "MECHANICAL": "机械",
    "ELECTRICAL": "电气",
    "SOFTWARE_PLC": "软件PLC",
    "VISION": "视觉",
    "ASSEMBLY": "装配",
    "COMMISSIONING": "现场调试",
}

# 任务类型 / 中文 specialty → 专业编码
TASK_TYPE_TO_DISCIPLINE: Dict[str, str] = {
    "MECHANICAL": "MECHANICAL",
    "ELECTRICAL": "ELECTRICAL",
    "SOFTWARE_PLC": "SOFTWARE_PLC",
    "SOFTWARE": "SOFTWARE_PLC",
    "PLC": "SOFTWARE_PLC",
    "VISION": "VISION",
    "ASSEMBLY": "ASSEMBLY",
    "COMMISSIONING": "COMMISSIONING",
    "DEBUG": "COMMISSIONING",
    "FIELD": "COMMISSIONING",
    "机械": "MECHANICAL",
    "机械设计": "MECHANICAL",
    "电气": "ELECTRICAL",
    "电气设计": "ELECTRICAL",
    "软件": "SOFTWARE_PLC",
    "软件PLC": "SOFTWARE_PLC",
    "PLC编程": "SOFTWARE_PLC",
    "视觉": "VISION",
    "装配": "ASSEMBLY",
    "装配调试": "ASSEMBLY",
    "现场调试": "COMMISSIONING",
    "调试": "COMMISSIONING",
}

DEFAULT_WEEKLY_HOURS = 40.0
LOAD_GREEN_MAX = 0.85  # <85% 绿灯
LOAD_YELLOW_MAX = 1.0  # 85%–100% 黄灯；>100% 红灯

REQUEST_INTERNAL = "INTERNAL_TRANSFER"
REQUEST_EXTERNAL = "EXTERNAL_OUTSOURCE"

SOURCE_ASSIGNMENT = "ASSIGNMENT"
SOURCE_STAFFING = "STAFFING"
SOURCE_MANUAL = "MANUAL"
SOURCE_OUTSOURCE_COVER = "OUTSOURCE_COVER"

CONFLICT_SCHEDULE = "SCHEDULE_OVERLAP"
CONFLICT_OVERLOAD = "WEEKLY_OVERLOAD"

FIELD_DISCIPLINES = frozenset({"COMMISSIONING"})


def load_level(rate: float) -> str:
    """负荷率 → 红绿灯。"""
    if rate > LOAD_YELLOW_MAX:
        return "RED"
    if rate >= LOAD_GREEN_MAX:
        return "YELLOW"
    return "GREEN"


def load_metrics(planned_hours: float, available_hours: float) -> Tuple[float, str]:
    """计算负荷率与灯色。可用工时为 0 且仍有计划投入时视为超负荷。"""
    planned = max(0.0, float(planned_hours or 0))
    available = float(available_hours or 0)
    if available <= 0:
        if planned > 0:
            return 1.01, "RED"
        return 0.0, "GREEN"
    rate = round(planned / available, 4)
    return rate, load_level(rate)


def normalize_discipline(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    key = str(raw).strip()
    if key in DISCIPLINES:
        return key
    upper = key.upper().replace(" ", "_").replace("-", "_")
    if upper in DISCIPLINES:
        return upper
    return TASK_TYPE_TO_DISCIPLINE.get(key) or TASK_TYPE_TO_DISCIPLINE.get(upper)
