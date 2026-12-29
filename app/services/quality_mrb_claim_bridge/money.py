# -*- coding: utf-8 -*-
"""金额与数量精度工具。"""

from decimal import Decimal, ROUND_HALF_UP

MONEY = Decimal("0.01")
QTY = Decimal("0.0001")


def money(value) -> Decimal:
    """货币金额保留两位小数。"""
    return Decimal(str(value or 0)).quantize(MONEY, rounding=ROUND_HALF_UP)


def qty(value) -> Decimal:
    """数量保留四位小数。"""
    return Decimal(str(value or 0)).quantize(QTY, rounding=ROUND_HALF_UP)


def hours(value) -> Decimal:
    """工时保留两位小数。"""
    return Decimal(str(value or 0)).quantize(MONEY, rounding=ROUND_HALF_UP)
