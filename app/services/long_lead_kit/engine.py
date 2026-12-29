# -*- coding: utf-8 -*-
"""
长交期齐套红绿灯判定引擎（纯函数，便于单测）。

规则：
- 红灯：关键长交期件 ETA 晚于装配需用日，或已超期未到货，或 T-7 窗口内未齐套
- 黄灯：交期缓冲不足 / 尚未下达采购单 / T-14 窗口内未齐套或 ETA 晚于开工日
- 绿灯：已齐套，或在途 ETA 满足节点且缓冲充足
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Iterable, List, Optional, Sequence


DEFAULT_LEAD_TIME_THRESHOLD_DAYS = 30
DEFAULT_BUFFER_DAYS = 5
DEFAULT_T14_WARNING_DAYS = 14
DEFAULT_T7_CRITICAL_DAYS = 7


class TrafficLight(str, Enum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


class CountdownAlert(str, Enum):
    """开工倒排预警级别。"""

    NONE = "NONE"
    T14 = "T14"  # 黄灯窗口
    T7 = "T7"  # 红灯窗口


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


def days_to_start(
    *,
    start_date: Optional[date],
    today: Optional[date] = None,
) -> Optional[int]:
    """距计划开工日剩余天数（可为负表示已开工）。"""
    if start_date is None:
        return None
    as_of = today or date.today()
    return (start_date - as_of).days


def determine_countdown_alert(
    *,
    start_date: Optional[date],
    today: Optional[date] = None,
    is_kitted: bool = False,
    eta: Optional[date] = None,
    t14_days: int = DEFAULT_T14_WARNING_DAYS,
    t7_days: int = DEFAULT_T7_CRITICAL_DAYS,
) -> str:
    """
    T-14 / T-7 倒排预警。

    - 已齐套 → NONE
    - 距开工 <= T-7 且（未齐套或 ETA 晚于开工）→ T7
    - 距开工 <= T-14 且（未齐套或 ETA 晚于开工）→ T14
    - 否则 NONE
    """
    if is_kitted or start_date is None:
        return CountdownAlert.NONE.value

    remaining = days_to_start(start_date=start_date, today=today)
    if remaining is None:
        return CountdownAlert.NONE.value

    eta_late = eta is not None and eta > start_date
    at_risk = (not is_kitted) or eta_late
    if not at_risk:
        return CountdownAlert.NONE.value

    if remaining <= int(t7_days):
        return CountdownAlert.T7.value
    if remaining <= int(t14_days):
        return CountdownAlert.T14.value
    return CountdownAlert.NONE.value


def determine_item_traffic_light(
    *,
    is_kitted: bool,
    has_purchase_order: bool,
    eta: Optional[date],
    required_date: Optional[date],
    today: Optional[date] = None,
    buffer_threshold_days: int = DEFAULT_BUFFER_DAYS,
    countdown_alert: Optional[str] = None,
) -> str:
    """
    物料级红绿灯判定。

    优先级：齐套 > 超期/晚到/T-7 > 无采购单/缓冲不足/T-14 > 绿灯。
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

    alert = (countdown_alert or "").upper()
    if alert == CountdownAlert.T7.value:
        return TrafficLight.RED.value

    if not has_purchase_order:
        return TrafficLight.YELLOW.value

    if alert == CountdownAlert.T14.value:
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


def calc_physical_kit_rate(kitted_count: int, total_count: int) -> float:
    """物理齐套率 = 已到齐物料行数 / 总行数。"""
    if total_count <= 0:
        return 1.0
    return round(float(kitted_count) / float(total_count), 4)


def calc_critical_kit_rate(critical_kitted: int, critical_total: int) -> float:
    """关键件齐套率 = 长交期/核心件已到齐比例。"""
    return calc_physical_kit_rate(critical_kitted, critical_total)


def coerce_date(value) -> Optional[date]:
    """将 date / ISO 字符串统一为 date，无法解析则返回 None。"""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def calc_latest_kit_date(etas: Sequence[Optional[date]]) -> Optional[date]:
    """预计最晚齐套日：未到物料中最晚 ETA。"""
    valid = [d for d in (coerce_date(e) for e in etas) if d is not None]
    if not valid:
        return None
    return max(valid)


def calc_stop_line_delay_days(
    *,
    latest_kit_date: Optional[date],
    start_date: Optional[date],
) -> int:
    """预计停线/延期天数：最晚齐套日相对开工日。"""
    if latest_kit_date is None or start_date is None:
        return 0
    return max(0, (latest_kit_date - start_date).days)


def summarize_station_readiness(
    rows: List[dict],
    *,
    start_date: Optional[date],
) -> dict:
    """
    按一组物料行汇总齐套指标（工站或整机）。

    rows 元素需含: is_kitted, is_critical/is_long_lead, eta, traffic_light
    """
    total = len(rows)
    kitted = sum(1 for r in rows if r.get("is_kitted"))
    critical_rows = [r for r in rows if r.get("is_critical") or r.get("is_long_lead")]
    critical_kitted = sum(1 for r in critical_rows if r.get("is_kitted"))
    pending_etas = [
        coerce_date(r.get("eta"))
        for r in rows
        if not r.get("is_kitted") and r.get("eta")
    ]
    latest = calc_latest_kit_date(pending_etas)
    lights = [r.get("traffic_light") for r in rows]
    return {
        "total_items": total,
        "kitted_items": kitted,
        "physical_kit_rate": calc_physical_kit_rate(kitted, total),
        "critical_total": len(critical_rows),
        "critical_kitted": critical_kitted,
        "critical_kit_rate": calc_critical_kit_rate(
            critical_kitted, len(critical_rows)
        ),
        "latest_kit_date": latest.isoformat() if latest else None,
        "stop_line_delay_days": calc_stop_line_delay_days(
            latest_kit_date=latest, start_date=start_date
        ),
        "traffic_light": determine_project_traffic_light(lights),
    }


def early_lock_status_from_context(
    *,
    current: str,
    has_purchase_order: bool,
    is_arrived: bool,
    eta: Optional[date],
    target_date: Optional[date],
    today: Optional[date] = None,
) -> str:
    """根据采购/到货上下文推导锁货状态。"""
    as_of = today or date.today()
    if is_arrived:
        return "ARRIVED"
    if has_purchase_order:
        if eta and target_date and eta > target_date:
            return "DELAYED"
        if eta and eta < as_of and not is_arrived:
            return "DELAYED"
        return "ORDERED"
    status = (current or "PENDING").upper()
    if status in ("LOCKED", "PENDING"):
        return status
    return "PENDING"
