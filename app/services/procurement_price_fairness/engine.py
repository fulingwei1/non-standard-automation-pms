# -*- coding: utf-8 -*-
"""
采购三方比价门禁与价格公允性判定引擎（纯函数，无 DB 依赖）。
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional, Sequence

from app.services.procurement_price_fairness.defaults import (
    DEFAULT_COMPARISON_THRESHOLD,
    DEFAULT_DEVIATION_RATIO,
    DEFAULT_MIN_QUOTE_COUNT,
    MONEY_QUANT,
    PRICE_QUANT,
    RATIO_QUANT,
)


def _d(value: Any, quant: Decimal = PRICE_QUANT) -> Decimal:
    try:
        if value is None or value == "":
            return Decimal("0").quantize(quant)
        return Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0").quantize(quant)


def money(value: Any) -> Decimal:
    return _d(value, MONEY_QUANT)


def unit_price(value: Any) -> Decimal:
    return _d(value, PRICE_QUANT)


def ratio(value: Any) -> Decimal:
    return _d(value, RATIO_QUANT)


def requires_three_way_comparison(
    estimated_amount: Any,
    threshold: Any = DEFAULT_COMPARISON_THRESHOLD,
) -> bool:
    """采购金额达到门槛时强制三方比价。"""
    return money(estimated_amount) >= money(threshold)


def count_valid_quotes(quotes: Iterable[Any]) -> int:
    """统计有效报价家数（is_valid=True 且单价>0）。"""
    count = 0
    for q in quotes:
        is_valid = True
        if isinstance(q, dict):
            is_valid = bool(q.get("is_valid", True))
            price = q.get("unit_price_untaxed", q.get("unit_price", 0))
        else:
            is_valid = bool(getattr(q, "is_valid", True))
            price = getattr(q, "unit_price_untaxed", None)
            if price is None:
                price = getattr(q, "unit_price", 0)
        if is_valid and unit_price(price) > 0:
            count += 1
    return count


def check_comparison_gate(
    *,
    estimated_amount: Any,
    quotes: Sequence[Any],
    threshold: Any = DEFAULT_COMPARISON_THRESHOLD,
    min_quote_count: int = DEFAULT_MIN_QUOTE_COUNT,
    is_single_source: bool = False,
    single_source_reason: Optional[str] = None,
    single_source_approved: bool = False,
) -> Dict[str, Any]:
    """
    三方比价门禁。

    返回:
      allowed: 是否允许定标
      need_single_source: 是否需要走单一来源特批
      valid_quote_count: 有效报价数
      reason: 说明
    """
    need_compare = requires_three_way_comparison(estimated_amount, threshold)
    valid_count = count_valid_quotes(quotes)
    result = {
        "need_compare": need_compare,
        "valid_quote_count": valid_count,
        "min_quote_count": int(min_quote_count),
        "threshold": str(money(threshold)),
        "estimated_amount": str(money(estimated_amount)),
        "allowed": True,
        "need_single_source": False,
        "reason": "ok",
    }
    if not need_compare:
        result["reason"] = "below_threshold"
        return result

    if valid_count >= int(min_quote_count):
        result["reason"] = "enough_quotes"
        return result

    # 不足三家：必须单一来源理由 + 特批
    result["need_single_source"] = True
    reason_ok = bool(single_source_reason and str(single_source_reason).strip())
    if not is_single_source or not reason_ok:
        result["allowed"] = False
        result["reason"] = "single_source_reason_required"
        return result
    if not single_source_approved:
        result["allowed"] = False
        result["reason"] = "single_source_approval_required"
        return result
    result["reason"] = "single_source_approved"
    return result


def find_lowest_untaxed_price(quotes: Sequence[Any]) -> Optional[Decimal]:
    prices: List[Decimal] = []
    for q in quotes:
        if isinstance(q, dict):
            if not bool(q.get("is_valid", True)):
                continue
            price = unit_price(q.get("unit_price_untaxed", q.get("unit_price", 0)))
        else:
            if not bool(getattr(q, "is_valid", True)):
                continue
            price = unit_price(
                getattr(q, "unit_price_untaxed", None)
                if getattr(q, "unit_price_untaxed", None) is not None
                else getattr(q, "unit_price", 0)
            )
        if price > 0:
            prices.append(price)
    if not prices:
        return None
    return min(prices)


def is_lowest_quote(selected_unit_price: Any, quotes: Sequence[Any]) -> bool:
    lowest = find_lowest_untaxed_price(quotes)
    if lowest is None:
        return True
    return unit_price(selected_unit_price) <= lowest


def calculate_deviation_ratio(
    current_unit_price: Any,
    historical_avg_price: Any,
) -> Decimal:
    """(当前价 - 历史均价) / 历史均价；历史均价为 0 时返回 0。"""
    current = unit_price(current_unit_price)
    hist = unit_price(historical_avg_price)
    if hist <= 0:
        return Decimal("0.0000")
    return ((current - hist) / hist).quantize(RATIO_QUANT, rounding=ROUND_HALF_UP)


def check_price_fairness(
    *,
    award_unit_price: Any,
    historical_avg_price: Any,
    quotes: Sequence[Any],
    deviation_threshold: Any = DEFAULT_DEVIATION_RATIO,
    require_premium_on_non_lowest: bool = True,
    premium_reason: Optional[str] = None,
    premium_approved: bool = False,
) -> Dict[str, Any]:
    """
    历史均价偏离红线 / 非最低价中标校验。

    超过阈值或非最低价中标时，强制溢价说明并需升级审批通过后方可定标。
    """
    deviation = calculate_deviation_ratio(award_unit_price, historical_avg_price)
    over_threshold = deviation > ratio(deviation_threshold)
    lowest = is_lowest_quote(award_unit_price, quotes)
    non_lowest = not lowest
    need_premium = over_threshold or (
        require_premium_on_non_lowest and non_lowest
    )
    reason_ok = bool(premium_reason and str(premium_reason).strip())
    result = {
        "deviation_ratio": str(deviation),
        "deviation_threshold": str(ratio(deviation_threshold)),
        "over_threshold": over_threshold,
        "is_lowest_award": lowest,
        "need_premium": need_premium,
        "allowed": True,
        "reason": "ok",
    }
    if not need_premium:
        return result
    if not reason_ok:
        result["allowed"] = False
        result["reason"] = "premium_reason_required"
        return result
    if not premium_approved:
        result["allowed"] = False
        result["reason"] = "premium_approval_required"
        return result
    result["reason"] = "premium_approved"
    return result


def weighted_average_price(
    prices_and_qtys: Sequence[tuple],
) -> Decimal:
    """加权均价 = Σ(price * qty) / Σ(qty)。"""
    total_amount = Decimal("0")
    total_qty = Decimal("0")
    for price, qty in prices_and_qtys:
        p = unit_price(price)
        q = _d(qty, Decimal("0.0001"))
        if q <= 0 or p < 0:
            continue
        total_amount += p * q
        total_qty += q
    if total_qty <= 0:
        return Decimal("0.0000")
    return (total_amount / total_qty).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
