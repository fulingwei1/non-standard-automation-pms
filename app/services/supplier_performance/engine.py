# -*- coding: utf-8 -*-
"""
供应商绩效评分与 IPO 集中度判定引擎（纯函数，便于单测）。
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.services.supplier_performance.defaults import (
    DEFAULT_CERT_WARN_DAYS,
    DEFAULT_GRADE_A_MIN,
    DEFAULT_GRADE_B_MIN,
    DEFAULT_GRADE_C_MIN,
    DEFAULT_IQC_WEIGHT,
    DEFAULT_OTD_WEIGHT,
    DEFAULT_PRICE_ANOMALY_RATIO,
    DEFAULT_PRICE_WEIGHT,
    DEFAULT_RESPONSE_WEIGHT,
    DEFAULT_SINGLE_VENDOR_REDLINE_PCT,
    DEFAULT_TOP5_REDLINE_PCT,
)

TWO = Decimal("0.01")
FOUR = Decimal("0.0001")


def _d(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    if value is None:
        return default
    return Decimal(str(value))


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= 0:
        return Decimal("0")
    return (numerator / denominator * Decimal("100")).quantize(FOUR, rounding=ROUND_HALF_UP)


def compute_otd_metrics(
    *,
    on_time_orders: int,
    late_orders: int,
    delay_days_sum: float = 0,
) -> Dict[str, Any]:
    """计算准时交货率与平均延误天数。"""
    total = int(on_time_orders) + int(late_orders)
    otd_rate = _pct(Decimal(on_time_orders), Decimal(total))
    avg_delay = Decimal("0")
    if late_orders > 0:
        avg_delay = (
            _d(delay_days_sum) / Decimal(late_orders)
        ).quantize(TWO, rounding=ROUND_HALF_UP)
    return {
        "total_orders": total,
        "on_time_orders": int(on_time_orders),
        "late_orders": int(late_orders),
        "otd_rate": otd_rate,
        "avg_delay_days": avg_delay,
    }


def compute_iqc_metrics(
    *,
    qualified_qty: Any,
    rejected_qty: Any,
    claim_count: int = 0,
    rework_count: int = 0,
) -> Dict[str, Any]:
    """计算来料批次合格率与索赔/返工次数。"""
    qualified = _d(qualified_qty)
    rejected = _d(rejected_qty)
    inspected = qualified + rejected
    pass_rate = _pct(qualified, inspected)
    return {
        "qualified_qty": qualified,
        "rejected_qty": rejected,
        "iqc_pass_rate": pass_rate,
        "claim_count": int(claim_count),
        "rework_count": int(rework_count),
    }


def score_from_rate(rate_pct: Any) -> Decimal:
    """将 0-100 比率映射为 0-100 得分。"""
    score = _d(rate_pct)
    if score < 0:
        return Decimal("0")
    if score > 100:
        return Decimal("100")
    return score.quantize(TWO, rounding=ROUND_HALF_UP)


def compute_price_score(
    *,
    supplier_avg_unit_price: Any,
    market_avg_unit_price: Any,
) -> Decimal:
    """价格竞争力：低于市场均价得分更高。"""
    supplier = _d(supplier_avg_unit_price)
    market = _d(market_avg_unit_price)
    if market <= 0 or supplier <= 0:
        return Decimal("70.00")
    ratio = (supplier / market).quantize(FOUR, rounding=ROUND_HALF_UP)
    if ratio <= Decimal("0.85"):
        return Decimal("100.00")
    if ratio <= Decimal("0.95"):
        return Decimal("90.00")
    if ratio <= Decimal("1.05"):
        return Decimal("80.00")
    if ratio <= Decimal("1.15"):
        return Decimal("65.00")
    if ratio <= Decimal("1.30"):
        return Decimal("50.00")
    return Decimal("30.00")


def compute_response_score(*, avg_response_hours: Any) -> Decimal:
    """响应速度：提交到确认的平均小时数越短越好。"""
    hours = _d(avg_response_hours)
    if hours <= 0:
        return Decimal("75.00")
    if hours <= 8:
        return Decimal("100.00")
    if hours <= 24:
        return Decimal("90.00")
    if hours <= 48:
        return Decimal("75.00")
    if hours <= 72:
        return Decimal("60.00")
    return Decimal("40.00")


def compute_overall_score(
    *,
    otd_rate: Any,
    iqc_pass_rate: Any,
    price_score: Any,
    response_score: Any,
    otd_weight: Any = DEFAULT_OTD_WEIGHT,
    iqc_weight: Any = DEFAULT_IQC_WEIGHT,
    price_weight: Any = DEFAULT_PRICE_WEIGHT,
    response_weight: Any = DEFAULT_RESPONSE_WEIGHT,
    claim_count: int = 0,
    rework_count: int = 0,
) -> Decimal:
    """按可配置权重计算综合分，索赔/返工轻微扣分。"""
    w_otd = _d(otd_weight)
    w_iqc = _d(iqc_weight)
    w_price = _d(price_weight)
    w_resp = _d(response_weight)
    total_w = w_otd + w_iqc + w_price + w_resp
    if total_w <= 0:
        total_w = Decimal("100")

    raw = (
        score_from_rate(otd_rate) * w_otd
        + score_from_rate(iqc_pass_rate) * w_iqc
        + score_from_rate(price_score) * w_price
        + score_from_rate(response_score) * w_resp
    ) / total_w

    penalty = Decimal(min(int(claim_count) + int(rework_count), 10)) * Decimal("0.5")
    score = (raw - penalty).quantize(TWO, rounding=ROUND_HALF_UP)
    if score < 0:
        return Decimal("0.00")
    if score > 100:
        return Decimal("100.00")
    return score


def assign_grade(
    overall_score: Any,
    *,
    grade_a_min: Any = DEFAULT_GRADE_A_MIN,
    grade_b_min: Any = DEFAULT_GRADE_B_MIN,
    grade_c_min: Any = DEFAULT_GRADE_C_MIN,
) -> str:
    """综合分映射 A/B/C/D。"""
    score = _d(overall_score)
    a_min = DEFAULT_GRADE_A_MIN if grade_a_min is None else _d(grade_a_min)
    b_min = DEFAULT_GRADE_B_MIN if grade_b_min is None else _d(grade_b_min)
    c_min = DEFAULT_GRADE_C_MIN if grade_c_min is None else _d(grade_c_min)
    if score >= a_min:
        return "A"
    if score >= b_min:
        return "B"
    if score >= c_min:
        return "C"
    return "D"


def cert_expiry_status(
    expiry: Optional[date],
    *,
    today: Optional[date] = None,
    warn_days: int = DEFAULT_CERT_WARN_DAYS,
) -> str:
    """资质到期状态：OK / WARN / EXPIRED / UNKNOWN。"""
    if expiry is None:
        return "UNKNOWN"
    as_of = today or date.today()
    if expiry < as_of:
        return "EXPIRED"
    if expiry <= as_of + timedelta(days=int(warn_days)):
        return "WARN"
    return "OK"


def detect_concentration_alerts(
    vendor_amounts: Sequence[Tuple[Any, Any]],
    *,
    single_redline_pct: Any = DEFAULT_SINGLE_VENDOR_REDLINE_PCT,
    top5_redline_pct: Any = DEFAULT_TOP5_REDLINE_PCT,
) -> Dict[str, Any]:
    """
    集中度红线：
    - 单家占比 > single_redline_pct
    - 前五占比 > top5_redline_pct
    vendor_amounts: [(vendor_id, amount), ...] 已按金额降序。
    """
    total = sum((_d(amount) for _, amount in vendor_amounts), Decimal("0"))
    rows: List[Dict[str, Any]] = []
    alerts: List[str] = []
    cumulative_top5 = Decimal("0")

    for idx, (vendor_id, amount) in enumerate(vendor_amounts):
        amt = _d(amount)
        share = _pct(amt, total) if total > 0 else Decimal("0")
        row = {
            "rank": idx + 1,
            "vendor_id": vendor_id,
            "amount": amt,
            "share_pct": share,
            "single_over_redline": share > _d(single_redline_pct),
        }
        rows.append(row)
        if idx < 5:
            cumulative_top5 += share
        if row["single_over_redline"]:
            alerts.append(f"VENDOR_{vendor_id}_OVER_SINGLE_REDLINE")

    top5_share = cumulative_top5.quantize(FOUR, rounding=ROUND_HALF_UP)
    top5_over = top5_share > _d(top5_redline_pct)
    if top5_over:
        alerts.append("TOP5_OVER_REDLINE")

    return {
        "total_amount": total,
        "top5_share_pct": top5_share,
        "top5_over_redline": top5_over,
        "single_redline_pct": _d(single_redline_pct),
        "top5_redline_pct": _d(top5_redline_pct),
        "rows": rows,
        "alerts": alerts,
    }


def detect_price_anomalies(
    material_prices: Iterable[Dict[str, Any]],
    *,
    anomaly_ratio: Any = DEFAULT_PRICE_ANOMALY_RATIO,
) -> List[Dict[str, Any]]:
    """
    同物料跨供应商单价异常：最高价 / 最低价 >= anomaly_ratio。
    每项需含 material_id/material_code、unit_price、vendor_id。
    """
    by_material: Dict[Any, List[Dict[str, Any]]] = {}
    for item in material_prices:
        key = item.get("material_id") or item.get("material_code")
        if key is None:
            continue
        by_material.setdefault(key, []).append(item)

    anomalies: List[Dict[str, Any]] = []
    threshold = _d(anomaly_ratio)
    for key, items in by_material.items():
        if len(items) < 2:
            continue
        prices = [_d(i.get("unit_price")) for i in items if _d(i.get("unit_price")) > 0]
        if len(prices) < 2:
            continue
        low = min(prices)
        high = max(prices)
        if low <= 0:
            continue
        ratio = (high / low).quantize(FOUR, rounding=ROUND_HALF_UP)
        if ratio >= threshold:
            anomalies.append(
                {
                    "material_key": key,
                    "min_price": low,
                    "max_price": high,
                    "ratio": ratio,
                    "supplier_count": len(items),
                    "items": items,
                }
            )
    anomalies.sort(key=lambda x: x["ratio"], reverse=True)
    return anomalies


def build_leaderboard_buckets(
    scores: Sequence[Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    """按等级拆分红黑榜：A 为红榜，D 为黑榜。"""
    red: List[Dict[str, Any]] = []
    black: List[Dict[str, Any]] = []
    for row in scores:
        grade = str(row.get("grade") or "D")
        if grade == "A":
            red.append(row)
        elif grade == "D":
            black.append(row)
    return {"red_list": red, "black_list": black, "all": list(scores)}
