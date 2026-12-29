# -*- coding: utf-8 -*-
"""金额精度工具：统一 Decimal(14,2)。"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Union

MoneyLike = Union[Decimal, int, float, str, None]

TWOPLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: MoneyLike) -> Decimal:
    """转换为两位小数 Decimal，None → 0.00。"""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def available(budget: MoneyLike, reserved: MoneyLike, actual: MoneyLike) -> Decimal:
    """可用余额 = 预算 - 占用 - 实际。"""
    return money(budget) - money(reserved) - money(actual)


def execution_rate(budget: MoneyLike, reserved: MoneyLike, actual: MoneyLike) -> Decimal:
    """执行率% = (占用 + 实际) / 预算 * 100。"""
    b = money(budget)
    if b <= ZERO:
        return ZERO
    used = money(reserved) + money(actual)
    return (used * Decimal("100") / b).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
