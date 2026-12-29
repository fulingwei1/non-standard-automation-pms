# -*- coding: utf-8 -*-
"""
长交期齐套红绿灯判定引擎（纯函数，便于单测）。

规则：
- 红灯：关键长交期件 ETA 晚于装配需用日，或已超期未到货
- 黄灯：交期缓冲不足（<= buffer_days）或尚未下达采购单
- 绿灯：已齐套，或在途 ETA 满足节点且缓冲充足
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Iterable, Optional


DEFAULT_LEAD_TIME_THRESHOLD_DAYS = 21
DEFAULT_BUFFER_DAYS = 5


class TrafficLight(str, Enum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


def is_long_lead_material(
    lead_time_days: Optional[int],
    *,
    threshold_days: int = DEFAULT_LEAD_TIME_THRESHOLD_DAYS,
    mark_is_long_lead: Optional[bool] = None,
    lead_time_override: Optional[int] = None,
) -> bool:
    """判定是否长交期物料：标记优先，否则按交期天数阈值。"""
    if mark_is_long_lead is not None:
        return bool(mark_is_long_lead)
    days = lead_time_override if lead_time_override is not None else lead_time_days
    if days is None:
        return False
    return int(days) >= int(threshold_days)


def calculate_delay_days(
    *,
    eta: Optional[date],
    required_date: Optional[date],
    today: Optional[date] = None,
    is_kitted: bool = False,
) -> int:
    """计算延误天数：已齐套为 0；有 ETA 相对需用日；无 ETA 相对今天。"""
    if is_kitted:
        return 0
    if required_date is None:
        return 0
    as_of = today or date.today()
    compare_date = eta if eta is not None else as_of
    delta = (compare_date - required_date).days
    return max(0, delta)


def calculate_buffer_days(
    *,
    eta: Optional[date],
    required_date: Optional[date],
    today: Optional[date] = None,
    is_kitted: bool = False,
) -> int:
    """计算剩余缓冲天数：ETA/今天 距离需用日的天数，已超期为 0。"""
    if is_kitted:
        return 999
    if required_date is None:
        return 0
    as_of = today or date.today()
    compare_date = eta if eta is not None else as_of
    return max(0, (required_date - compare_date).days)


def determine_item_traffic_light(
    *,
    is_kitted: bool,
    has_purchase_order: bool,
    eta: Optional[date],
    required_date: Optional[date],
    today: Optional[date] = None,
    buffer_threshold_days: int = DEFAULT_BUFFER_DAYS,
) -> str:
    """
    物料级红绿灯判定。

    优先级：齐套 > 超期/晚到 > 无采购单/缓冲不足 > 绿灯。
    """
    if is_kitted:
        return TrafficLight.GREEN.value

    as_of = today or date.today()
    delay = calculate_delay_days(
        eta=eta, required_date=required_date, today=as_of, is_kitted=False
    )
    if delay > 0:
        return TrafficLight.RED.value

    if required_date is not None and eta is None and as_of > required_date:
        return TrafficLight.RED.value

    if not has_purchase_order:
        return TrafficLight.YELLOW.value

    buffer = calculate_buffer_days(
        eta=eta, required_date=required_date, today=as_of, is_kitted=False
    )
    if required_date is not None and buffer <= int(buffer_threshold_days):
        return TrafficLight.YELLOW.value

    return TrafficLight.GREEN.value


def determine_project_traffic_light(item_lights: Iterable[str]) -> str:
    """项目级红绿灯：有红则红，否则有黄则黄，全绿则绿；无物料默认绿。"""
    lights = {str(x).upper() for x in item_lights if x}
    if not lights:
        return TrafficLight.GREEN.value
    if TrafficLight.RED.value in lights:
        return TrafficLight.RED.value
    if TrafficLight.YELLOW.value in lights:
        return TrafficLight.YELLOW.value
    return TrafficLight.GREEN.value
