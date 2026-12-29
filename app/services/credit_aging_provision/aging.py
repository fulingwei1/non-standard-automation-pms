# -*- coding: utf-8 -*-
"""IPO 标准应收账龄分层。"""

from datetime import date
from typing import Dict, Optional, Tuple

from app.services.credit_aging_provision.constants import (
    AGING_BUCKET_LABELS,
    AGING_DAY_BOUNDS,
)


def aging_days(basis_date: Optional[date], as_of: date) -> int:
    """自基准日至测算日的天数；无基准日返回 0。"""
    if not basis_date:
        return 0
    delta = (as_of - basis_date).days
    return max(0, delta)


def resolve_bucket(days: int) -> str:
    """按天数落入 IPO 账龄段（边界含上界）。"""
    for bucket, upper in AGING_DAY_BOUNDS:
        if upper is None:
            return bucket
        if days <= upper:
            return bucket
    return "OVER_5Y"


def bucket_for_dates(
    issue_date: Optional[date],
    due_date: Optional[date],
    as_of: date,
    basis: str = "ISSUE_DATE",
) -> Tuple[str, int, Optional[date]]:
    """返回 (bucket, days, basis_date)。"""
    if basis == "DUE_DATE":
        base = due_date or issue_date
    else:
        base = issue_date or due_date
    days = aging_days(base, as_of)
    return resolve_bucket(days), days, base


def empty_bucket_totals() -> Dict[str, Dict]:
    return {
        key: {"label": AGING_BUCKET_LABELS[key], "count": 0, "amount": 0}
        for key in AGING_BUCKET_LABELS
    }
