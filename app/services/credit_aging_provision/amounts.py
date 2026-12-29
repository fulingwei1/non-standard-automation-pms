# -*- coding: utf-8 -*-
"""金额 Decimal 工具（Numeric(14,2) 精度）。"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

TWOPLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Any) -> Decimal:
    """转为两位小数金额。"""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def pct(value: Any) -> Decimal:
    """转为四位小数比例。"""
    if value is None:
        return Decimal("0.0000")
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def apply_rate(amount: Decimal, rate_pct: Decimal) -> Decimal:
    """按百分比计提：amount * rate_pct / 100。"""
    base = money(amount)
    rate = pct(rate_pct)
    return money(base * rate / Decimal("100"))
