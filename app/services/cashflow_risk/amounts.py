# -*- coding: utf-8 -*-
"""金额与比率精度工具。"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Union

NumberLike = Union[Decimal, float, int, str, None]


def money(value: NumberLike) -> Decimal:
    """金额量化到分。"""
    if value is None or value == "":
        return Decimal("0.00")
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def pct(value: NumberLike, places: str = "0.0001") -> Decimal:
    """百分比量化。"""
    if value is None or value == "":
        return Decimal("0.0000")
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def to_float(value: Any) -> float:
    return float(money(value) if isinstance(value, (Decimal, int, float, str)) else 0)
