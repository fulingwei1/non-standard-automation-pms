# -*- coding: utf-8 -*-
"""
应收账款账龄分桶服务

分段：未到期 / 0-30 / 31-90 / 91-180 / 181-365 / 1年以上
空到期日计入 not_due，且必须进入 total_unpaid。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Optional

from app.services.sales.ar_reconciliation import money

AGING_BUCKET_KEYS = (
    "not_due",
    "0-30",
    "31-90",
    "91-180",
    "181-365",
    "over_1y",
)

# 前端兼容别名
AGING_KEY_ALIASES = {
    "not_due": ("not_due", "current", "no_due_date"),
    "0-30": ("0-30", "days_1_30", "days_0_30"),
    "31-90": ("31-90", "days_31_90", "31-60", "61-90"),
    "91-180": ("91-180", "days_91_180", "90+"),
    "181-365": ("181-365", "days_181_365"),
    "over_1y": ("over_1y", "days_365_plus", "1y+"),
}


def empty_aging_buckets() -> dict[str, dict[str, Any]]:
    return {
        key: {"count": 0, "amount": Decimal("0.00")}
        for key in AGING_BUCKET_KEYS
    }


def days_overdue(due_date: Optional[date], today: Optional[date] = None) -> Optional[int]:
    """有到期日返回 (today - due_date).days；无到期日返回 None。"""
    if due_date is None:
        return None
    ref = today or date.today()
    return (ref - due_date).days


def classify_aging_bucket(days: Optional[int]) -> str:
    """
    账龄分桶（边界含下含上按业务约定）：
    - None 或 <0 → not_due
    - 0..30 → 0-30
    - 31..90 → 31-90
    - 91..180 → 91-180
    - 181..365 → 181-365
    - >365 → over_1y
    """
    if days is None or days < 0:
        return "not_due"
    if days <= 30:
        return "0-30"
    if days <= 90:
        return "31-90"
    if days <= 180:
        return "91-180"
    if days <= 365:
        return "181-365"
    return "over_1y"


def unpaid_of(invoice: Any) -> Decimal:
    total = money(getattr(invoice, "total_amount", None) or getattr(invoice, "amount", 0))
    paid = money(getattr(invoice, "paid_amount", 0))
    return money(total - paid)


def accumulate_aging(
    invoices: Iterable[Any],
    *,
    today: Optional[date] = None,
) -> dict[str, Any]:
    """
    汇总账龄。只统计 unpaid > 0 的发票。
    返回 total_unpaid + aging_buckets（amount 为 Decimal）。
    """
    ref = today or date.today()
    buckets = empty_aging_buckets()
    total_unpaid = Decimal("0.00")

    for invoice in invoices:
        unpaid = unpaid_of(invoice)
        if unpaid <= 0:
            continue
        total_unpaid = money(total_unpaid + unpaid)
        due = getattr(invoice, "due_date", None)
        bucket = classify_aging_bucket(days_overdue(due, ref))
        buckets[bucket]["count"] += 1
        buckets[bucket]["amount"] = money(buckets[bucket]["amount"] + unpaid)

    return {
        "total_unpaid": total_unpaid,
        "aging_buckets": buckets,
    }


def serialize_aging(result: dict[str, Any]) -> dict[str, Any]:
    """响应序列化：Decimal → float，并附带前端兼容键。"""
    buckets = result["aging_buckets"]
    serialized = {}
    for key in AGING_BUCKET_KEYS:
        entry = {
            "count": buckets[key]["count"],
            "amount": float(money(buckets[key]["amount"])),
        }
        serialized[key] = entry
        for alias in AGING_KEY_ALIASES.get(key, ()):
            if alias not in serialized:
                serialized[alias] = entry

    return {
        "total_unpaid": float(money(result["total_unpaid"])),
        "aging_buckets": serialized,
    }
