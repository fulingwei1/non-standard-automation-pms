# -*- coding: utf-8 -*-
"""金额与数量精度工具。"""

from decimal import Decimal, ROUND_HALF_UP

QTY = Decimal("0.0001")
MONEY = Decimal("0.01")
PRICE = Decimal("0.0001")


def as_qty(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(QTY, rounding=ROUND_HALF_UP)


def as_price(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(PRICE, rounding=ROUND_HALF_UP)


def as_money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(MONEY, rounding=ROUND_HALF_UP)


def line_amount(quantity, unit_price) -> Decimal:
    return as_money(as_qty(quantity) * as_price(unit_price))
