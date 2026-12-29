# -*- coding: utf-8 -*-
"""
付款节点资金占用与真实净毛利测算（纯函数，可单测）。

事件驱动现金流：
- 成本按投入节奏累计流出
- 回款按付款节点比例与预计天数累计流入
- 占用 = max(0, 累计成本 − 累计回款)
- 利息 = Σ 占用 × 年化利率 × 天数/365
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from app.services.cashflow_risk.amounts import money, pct

NumberLike = Union[Decimal, float, int, str, None]

DEFAULT_PAYMENT_TYPES = ("ADVANCE", "DELIVERY", "ACCEPTANCE", "WARRANTY")
DEFAULT_COST_PHASES = (
    {"phase": "MATERIAL", "ratio": 40, "day": 30},
    {"phase": "MANUFACTURE", "ratio": 30, "day": 60},
    {"phase": "ASSEMBLY", "ratio": 20, "day": 100},
    {"phase": "FIELD", "ratio": 10, "day": 140},
)
DEFAULT_NODE_DAYS = {
    "ADVANCE": 0,
    "DELIVERY": 90,
    "ACCEPTANCE": 150,
    "WARRANTY": 365,
}


def parse_payment_scheme(scheme: str) -> List[Decimal]:
    """解析如 '3-3-3-1' / '0-5-4-1' 为百分比列表（合计 100）。"""
    raw = (scheme or "").strip().replace(":", "-").replace("/", "-")
    if not raw:
        raise ValueError("付款方案不能为空")
    parts = [p.strip() for p in raw.split("-") if p.strip() != ""]
    if len(parts) < 2:
        raise ValueError("付款方案至少两期，例如 3-3-3-1")
    nums = [Decimal(p) for p in parts]
    total = sum(nums)
    if total <= 0:
        raise ValueError("付款比例合计必须大于 0")
    if total == Decimal("10"):
        return [n * Decimal("10") for n in nums]
    if total == Decimal("100"):
        return nums
    return [money(n * Decimal("100") / total) for n in nums]


def _normalize_payment_nodes(
    ratios: Sequence[Decimal],
    node_days: Optional[Sequence[int]] = None,
    payment_types: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    types = list(payment_types) if payment_types else list(DEFAULT_PAYMENT_TYPES)
    while len(types) < len(ratios):
        types.append(f"NODE_{len(types) + 1}")
    days_src = list(node_days) if node_days is not None else [
        DEFAULT_NODE_DAYS.get(t, 30 * (i + 1)) for i, t in enumerate(types)
    ]
    while len(days_src) < len(ratios):
        days_src.append(days_src[-1] + 30 if days_src else 0)
    return [
        {
            "payment_type": types[i],
            "ratio": pct(ratio),
            "day": int(days_src[i]),
        }
        for i, ratio in enumerate(ratios)
    ]


def _normalize_cost_schedule(
    total_cost: Decimal,
    cost_schedule: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    schedule = list(cost_schedule) if cost_schedule else list(DEFAULT_COST_PHASES)
    ratio_sum = sum(Decimal(str(item.get("ratio", 0))) for item in schedule)
    if ratio_sum <= 0:
        raise ValueError("成本投入节奏比例合计必须大于 0")
    out = []
    for item in schedule:
        ratio = Decimal(str(item.get("ratio", 0)))
        amount = money(total_cost * ratio / ratio_sum)
        out.append(
            {
                "phase": str(item.get("phase") or "COST"),
                "ratio": pct(ratio * Decimal("100") / ratio_sum)
                if ratio_sum != Decimal("100")
                else pct(ratio),
                "day": int(item.get("day", 0)),
                "amount": amount,
            }
        )
    diff = money(total_cost - sum(x["amount"] for x in out))
    if out and diff != Decimal("0.00"):
        out[-1]["amount"] = money(out[-1]["amount"] + diff)
    return out


def risk_level_for(
    *,
    net_margin_after: Decimal,
    redline: Decimal,
    advance_ratio: Decimal,
    peak_occupation: Decimal,
    contract_amount: Decimal,
) -> str:
    """资金占用风险等级。"""
    if advance_ratio <= 0:
        return "RED"
    if net_margin_after < redline:
        return "RED"
    peak_ratio = (
        Decimal("0")
        if contract_amount <= 0
        else peak_occupation * Decimal("100") / contract_amount
    )
    if net_margin_after < redline + Decimal("3") or peak_ratio >= Decimal("40"):
        return "YELLOW"
    return "GREEN"


def _risk_flags(
    advance_ratio: Decimal, net_margin_after: Decimal, redline: Decimal
) -> List[str]:
    flags = []
    if advance_ratio <= 0:
        flags.append("ZERO_ADVANCE")
    if net_margin_after < redline:
        flags.append("NET_MARGIN_BELOW_REDLINE")
    return flags


def _scheme_label(payment_scheme: Optional[str], ratios: Sequence[Decimal]) -> str:
    if all(r % 10 == 0 for r in ratios) and sum(ratios) == Decimal("100"):
        return "-".join(str(int(r / 10)) for r in ratios)
    return payment_scheme or "-".join(str(float(r)) for r in ratios)


def calculate_capital_occupation(
    *,
    contract_amount: NumberLike,
    total_cost: NumberLike,
    payment_scheme: Optional[str] = None,
    payment_ratios: Optional[Sequence[NumberLike]] = None,
    payment_node_days: Optional[Sequence[int]] = None,
    payment_types: Optional[Sequence[str]] = None,
    cost_schedule: Optional[Sequence[Dict[str, Any]]] = None,
    annual_capital_cost_rate: NumberLike = 6,
    net_margin_redline: NumberLike = 15,
) -> Dict[str, Any]:
    """计算峰值垫资、利息成本、扣息前后毛利率与风险等级。"""
    amount = money(contract_amount)
    cost = money(total_cost)
    if amount <= 0:
        raise ValueError("合同/报价金额必须大于 0")
    if cost < 0:
        raise ValueError("成本不能为负数")

    if payment_ratios is not None:
        ratios = [Decimal(str(r)) for r in payment_ratios]
        if sum(ratios) == Decimal("10"):
            ratios = [r * Decimal("10") for r in ratios]
    elif payment_scheme:
        ratios = parse_payment_scheme(payment_scheme)
    else:
        ratios = [Decimal("30"), Decimal("30"), Decimal("30"), Decimal("10")]

    ratio_total = sum(ratios)
    if abs(ratio_total - Decimal("100")) > Decimal("0.5"):
        ratios = [money(r * Decimal("100") / ratio_total) for r in ratios]
        ratios[-1] = money(Decimal("100") - sum(ratios[:-1]))

    nodes = _normalize_payment_nodes(ratios, payment_node_days, payment_types)
    for node in nodes:
        node["amount"] = money(amount * node["ratio"] / Decimal("100"))

    costs = _normalize_cost_schedule(cost, cost_schedule)
    rate = pct(annual_capital_cost_rate)
    redline = pct(net_margin_redline)

    day_map: Dict[int, List[Tuple[str, Decimal]]] = {}
    for c in costs:
        day_map.setdefault(int(c["day"]), []).append(("COST", money(c["amount"])))
    for n in nodes:
        day_map.setdefault(int(n["day"]), []).append(("INFLOW", money(n["amount"])))

    cum_cost = Decimal("0.00")
    cum_inflow = Decimal("0.00")
    peak = Decimal("0.00")
    interest = Decimal("0.00")
    last_day = 0
    occupation = Decimal("0.00")
    timeline: List[Dict[str, Any]] = []

    for day in sorted(day_map.keys()):
        if day > last_day and occupation > 0:
            days = day - last_day
            interest = money(
                interest
                + occupation * rate / Decimal("100") * Decimal(days) / Decimal("365")
            )
        for kind, amt in day_map[day]:
            if kind == "COST":
                cum_cost = money(cum_cost + amt)
            else:
                cum_inflow = money(cum_inflow + amt)
        occupation = money(max(Decimal("0.00"), cum_cost - cum_inflow))
        if occupation > peak:
            peak = occupation
        timeline.append(
            {
                "day": day,
                "cum_cost": float(cum_cost),
                "cum_inflow": float(cum_inflow),
                "occupation": float(occupation),
            }
        )
        last_day = day

    gross_profit = money(amount - cost)
    gross_margin_before = pct(
        Decimal("0") if amount == 0 else gross_profit * Decimal("100") / amount
    )
    net_profit = money(gross_profit - interest)
    net_margin_after = pct(
        Decimal("0") if amount == 0 else net_profit * Decimal("100") / amount
    )
    advance_ratio = pct(nodes[0]["ratio"] if nodes else 0)
    level = risk_level_for(
        net_margin_after=net_margin_after,
        redline=redline,
        advance_ratio=advance_ratio,
        peak_occupation=peak,
        contract_amount=amount,
    )

    return {
        "contract_amount": float(amount),
        "total_cost": float(cost),
        "payment_scheme": _scheme_label(payment_scheme, ratios),
        "payment_nodes": [
            {
                "payment_type": n["payment_type"],
                "ratio": float(n["ratio"]),
                "day": n["day"],
                "amount": float(n["amount"]),
            }
            for n in nodes
        ],
        "cost_schedule": [
            {
                "phase": c["phase"],
                "ratio": float(c["ratio"]),
                "day": c["day"],
                "amount": float(c["amount"]),
            }
            for c in costs
        ],
        "annual_capital_cost_rate": float(rate),
        "net_margin_redline": float(redline),
        "peak_occupation": float(peak),
        "interest_cost": float(interest),
        "gross_margin_before": float(gross_margin_before),
        "net_margin_after": float(net_margin_after),
        "margin_delta": float(pct(gross_margin_before - net_margin_after)),
        "risk_level": level,
        "risk_flags": _risk_flags(advance_ratio, net_margin_after, redline),
        "timeline": timeline,
    }
