# -*- coding: utf-8 -*-
"""外协闭环金额与数量 Decimal 工具。禁止用 float 存钱。"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

MONEY_QUANT = Decimal("0.01")
QTY_QUANT = Decimal("0.0001")
ZERO_MONEY = Decimal("0.00")
ZERO_QTY = Decimal("0.0000")


def to_decimal(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    """将输入转为 Decimal，失败时返回默认值。"""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def money(value: Any) -> Decimal:
    """金额量化到分。"""
    return to_decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def qty(value: Any) -> Decimal:
    """数量量化到四位小数。"""
    return to_decimal(value).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def calc_tax(base: Any, tax_rate: Any) -> Decimal:
    """按税率计算税额。"""
    rate = to_decimal(tax_rate)
    return money(money(base) * rate / Decimal("100"))


def calc_total(process_fee: Any, rush_fee: Any, defect_deduction: Any, tax_amount: Any) -> Decimal:
    """合计 = 加工费 + 加急费 - 不良扣款 + 税额。"""
    return money(money(process_fee) + money(rush_fee) - money(defect_deduction) + money(tax_amount))
