# -*- coding: utf-8 -*-
"""IPO 存货账实核查常量与库龄规则。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional, Tuple

# 发出商品库龄分段（按用户需求）
AGING_BUCKETS: Tuple[Tuple[str, int, Optional[int], str], ...] = (
    ("0_6M", 0, 182, "0-6个月"),
    ("6_12M", 183, 365, "6-12个月"),
    ("1_2Y", 366, 730, "1-2年"),
    ("OVER_2Y", 731, None, "2年以上"),
)

BUCKET_LABELS = {code: label for code, _, _, label in AGING_BUCKETS}

CATEGORY_SHIPPED_OVERDUE = "SHIPPED_OVERDUE"
CATEGORY_STALE_STOCK = "STALE_STOCK"
CATEGORY_IN_TRANSIT = "IN_TRANSIT"
CATEGORY_OVER_BOM = "OVER_BOM"
CATEGORY_ORPHAN_ISSUE = "ORPHAN_ISSUE"
CATEGORY_POST_CLOSE_ISSUE = "POST_CLOSE_ISSUE"
CATEGORY_CROSS_PROJECT = "CROSS_PROJECT"

CONSUMPTION_CATEGORIES = (
    CATEGORY_OVER_BOM,
    CATEGORY_ORPHAN_ISSUE,
    CATEGORY_POST_CLOSE_ISSUE,
    CATEGORY_CROSS_PROJECT,
)

DEFAULT_OVERDUE_DAYS = 180
DEFAULT_OVER_BOM_PCT = Decimal("0.15")
DEFAULT_STALE_DAYS_180 = 180
DEFAULT_STALE_DAYS_365 = 365

# 跌价提示比例（按库龄段粗估）
IMPAIRMENT_RATES = {
    "0_6M": Decimal("0"),
    "6_12M": Decimal("0.10"),
    "1_2Y": Decimal("0.30"),
    "OVER_2Y": Decimal("1.00"),
}

SHIPPED_OPEN_STATUSES = ("SHIPPED", "ARRIVED", "CUSTOMER_SIGNED")
DELIVERY_OPEN_STATUSES = ("shipped", "received")
ISSUE_ACTIVE_STATUSES = ("ISSUED", "COMPLETED", "APPROVED")
CLOSED_PROJECT_STAGES = ("S9", "CLOSED")

MONEY_Q = Decimal("0.01")
QTY_Q = Decimal("0.0001")
RATE_Q = Decimal("0.0001")


def money(amount: Any) -> Decimal:
    return Decimal(str(amount or 0)).quantize(MONEY_Q, rounding=ROUND_HALF_UP)


def qty(amount: Any) -> Decimal:
    return Decimal(str(amount or 0)).quantize(QTY_Q, rounding=ROUND_HALF_UP)


def rate_value(amount: Any) -> Decimal:
    return Decimal(str(amount or 0)).quantize(RATE_Q, rounding=ROUND_HALF_UP)


def to_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return date.fromisoformat(value[:10])
    return None


def aging_days(start: Optional[date], as_of: date) -> int:
    if start is None:
        return 0
    return max(0, (as_of - start).days)


def aging_bucket(days: int) -> str:
    for code, low, high, _ in AGING_BUCKETS:
        if high is None:
            if days >= low:
                return code
        elif low <= days <= high:
            return code
    return "0_6M"


def impairment_hint(amount: Decimal, bucket: str) -> Decimal:
    rate = IMPAIRMENT_RATES.get(bucket, Decimal("0"))
    return money(money(amount) * rate)
