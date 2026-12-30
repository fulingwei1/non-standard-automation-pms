# -*- coding: utf-8 -*-
"""字段级解析：日期、会计期间、金额与文本。解析失败一律返回 None，由清洗规则逐行拦截。"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Optional, Tuple

from app.common.date_range import get_month_range_by_ym

_DATE_RE = re.compile(
    r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?(?:[ T].*)?$"
)
_COMPACT_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_PERIOD_RE = re.compile(r"^(\d{4})(?:[-/.年]?)(\d{1,2})(?:月|期)?$")
_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,2})?$")
_MIN_YEAR, _MAX_YEAR = 1900, 2200


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def to_text(value: Any) -> Optional[str]:
    """标量转去空白文本；空值与复合结构返回 None。"""
    if is_blank(value) or isinstance(value, (dict, list, tuple)):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_date(value: Any) -> Optional[date]:
    """解析常见日期格式，非法日历日期返回 None。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = to_text(value)
    if not text:
        return None
    match = _COMPACT_DATE_RE.match(text) or _DATE_RE.match(text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    if not _MIN_YEAR <= year <= _MAX_YEAR:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_period(value: Any) -> Optional[str]:
    """把 2026-1 / 202601 / 2026年1期 等归一为 YYYY-MM。"""
    match = _PERIOD_RE.match(to_text(value) or "")
    if not match:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    if not (_MIN_YEAR <= year <= _MAX_YEAR and 1 <= month <= 12):
        return None
    return f"{year:04d}-{month:02d}"


def period_of(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def period_range(period: str) -> Tuple[date, date]:
    return get_month_range_by_ym(int(period[:4]), int(period[5:7]))


def parse_decimal(value: Any, *, places: int = 2, max_digits: int = 14) -> Optional[Decimal]:
    """解析有限定点数；NaN、Infinity、超出列精度均视为无法解析。"""
    if is_blank(value) or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "").replace("，", "")
    text = text.lstrip("¥￥").strip()
    if len(text) > 40 or not _NUMBER_RE.match(text):
        return None
    try:
        number = Decimal(text)
        if not number.is_finite():
            return None
        if abs(number) >= Decimal(10) ** (max_digits - places):
            return None
        rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    if abs(rounded) >= Decimal(10) ** (max_digits - places):
        return None
    return rounded


def parse_flag(value: Any) -> bool:
    return (to_text(value) or "").lower() in ("1", "true", "y", "yes", "是")


def dumps_payload(obj: Any) -> str:
    def _default(o: Any) -> Any:
        if isinstance(o, Decimal):
            return format(o, "f")
        if isinstance(o, date):
            return o.isoformat()
        return str(o)

    return json.dumps(obj, ensure_ascii=False, default=_default)


def loads_payload(text: Optional[str], fallback: Any) -> Any:
    if not text:
        return fallback
    try:
        return json.loads(text)
    except ValueError:
        return fallback
