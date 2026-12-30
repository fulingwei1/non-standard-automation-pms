# -*- coding: utf-8 -*-
"""收入合规辅助：租户、金额、截止性窗口、里程碑解析。"""

from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status

from app.models.user import User
from app.services.revenue_compliance.constants import (
    CUTOFF_POST_DAYS,
    CUTOFF_PRE_DAYS,
    DEFAULT_AMOUNT_VARIANCE_PCT,
)

MONEY_QUANT = Decimal("0.01")


def require_tenant_id(user: User) -> int:
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号缺少租户上下文，无法操作收入合规数据",
        )
    return int(tid)


def money(value: Any) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def pct_diff(a: Decimal, b: Decimal) -> Decimal:
    """相对偏差百分比；基准为 a（为 0 时用 b）。"""
    base = a if a != 0 else b
    if base == 0:
        return Decimal("0.00") if a == b else Decimal("100.00")
    return (abs(a - b) / abs(base) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def parse_milestone_splits(raw: Optional[str]) -> List[Dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return data


def validate_milestone_splits(splits: List[Dict[str, Any]]) -> Tuple[bool, str]:
    if not splits:
        return False, "MILESTONE 模式必须配置履约义务拆分比例"
    total = Decimal("0")
    for item in splits:
        if not isinstance(item, dict):
            return False, "拆分项格式无效"
        name = str(item.get("name") or "").strip()
        if not name:
            return False, "拆分项缺少 name"
        try:
            ratio = Decimal(str(item.get("ratio", 0)))
        except Exception:
            return False, f"拆分项 {name} 比例无效"
        if ratio <= 0:
            return False, f"拆分项 {name} 比例必须大于 0"
        total += ratio
    if abs(total - Decimal("100")) > Decimal("0.01"):
        return False, f"履约义务拆分比例合计须为 100，当前为 {total}"
    return True, "ok"


def month_end(d: date) -> date:
    last = calendar.monthrange(d.year, d.month)[1]
    return date(d.year, d.month, last)


def is_quarter_end_month(month: int) -> bool:
    return month in (3, 6, 9, 12)


def cutoff_window_for(balance_sheet_date: date) -> Tuple[date, date]:
    """资产负债表日前后窗口：如 12/25–次年 1/10。"""
    start = balance_sheet_date - timedelta(days=CUTOFF_PRE_DAYS)
    end = balance_sheet_date + timedelta(days=CUTOFF_POST_DAYS)
    return start, end


def nearby_balance_sheet_dates(as_of: date) -> List[date]:
    """取与 as_of 邻近的月末/季末/年末资产负债表日。"""
    candidates: List[date] = []
    # 当月月末
    candidates.append(month_end(as_of))
    # 上月月末
    if as_of.month == 1:
        prev = date(as_of.year - 1, 12, 31)
    else:
        prev = month_end(date(as_of.year, as_of.month - 1, 1))
    candidates.append(prev)
    # 年末
    candidates.append(date(as_of.year, 12, 31))
    if as_of.month <= 1:
        candidates.append(date(as_of.year - 1, 12, 31))
    # 去重
    seen = set()
    result = []
    for d in candidates:
        if d not in seen:
            seen.add(d)
            result.append(d)
    return result


def in_any_cutoff_window(check_date: Optional[date], as_of: Optional[date] = None) -> bool:
    if check_date is None:
        return False
    ref = as_of or date.today()
    for bsd in nearby_balance_sheet_dates(ref):
        start, end = cutoff_window_for(bsd)
        if start <= check_date <= end:
            return True
        # 也检查 check_date 自身附近的资产负债表日
        for bsd2 in nearby_balance_sheet_dates(check_date):
            s2, e2 = cutoff_window_for(bsd2)
            if s2 <= check_date <= e2:
                return True
    return False


def dates_inverted(earlier: Optional[date], later: Optional[date]) -> bool:
    """若 later 早于 earlier 则倒挂。"""
    if earlier is None or later is None:
        return False
    return later < earlier


def amount_exceeds_threshold(
    left: Decimal,
    right: Decimal,
    threshold_pct: Optional[Decimal] = None,
) -> bool:
    thr = threshold_pct if threshold_pct is not None else DEFAULT_AMOUNT_VARIANCE_PCT
    return pct_diff(left, right) > thr
