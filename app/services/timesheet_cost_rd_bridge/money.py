# -*- coding: utf-8 -*-
"""金额与工时精度工具。"""

from decimal import Decimal, ROUND_HALF_UP

TWOPLACES = Decimal("0.01")
FOURPLACES = Decimal("0.0001")
HARD_DAILY_LIMIT = Decimal("24")
WARN_DAILY_LIMIT = Decimal("12")

OVERTIME_RATE = {
    "NORMAL": Decimal("1"),
    "OVERTIME": Decimal("1.5"),
    "WEEKEND": Decimal("2"),
    "HOLIDAY": Decimal("3"),
    "COMP_TIME": Decimal("0"),
    "LEAVE": Decimal("0"),
}


def money(value) -> Decimal:
    """金额保留两位小数（四舍五入）。"""
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def factor(value) -> Decimal:
    """负担系数保留四位小数。"""
    return Decimal(str(value)).quantize(FOURPLACES, rounding=ROUND_HALF_UP)


def hours_value(value) -> Decimal:
    """工时保留两位小数。"""
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def labor_amount(hours, base_rate, burden, overtime_type: str) -> Decimal:
    """工时 × 基本时薪 × 负担系数 × 加班倍率。"""
    mult = OVERTIME_RATE.get(overtime_type)
    if mult is None:
        raise ValueError(f"未知工时类型: {overtime_type}")
    return money(hours_value(hours) * money(base_rate) * factor(burden) * mult)
