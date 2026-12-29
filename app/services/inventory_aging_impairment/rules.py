"""库龄分层、跌价计提与呆滞识别规则。金额一律 Decimal(14,2)。"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.common.date_range import get_month_range_by_ym

# 标准账龄段（闭区间天数）
AGING_BUCKETS: Tuple[Tuple[str, int, Optional[int], str], ...] = (
    ("0_90", 0, 90, "0–90天"),
    ("91_180", 91, 180, "91–180天"),
    ("181_365", 181, 365, "181–365天"),
    ("1_2Y", 366, 730, "1–2年"),
    ("OVER_2Y", 731, None, "2年以上"),
)

BUCKET_LABELS = {code: label for code, _, _, label in AGING_BUCKETS}

INVENTORY_CLASSES = (
    "RAW_MATERIAL",  # 原材料
    "WIP",  # 在制品
    "SEMI_FINISHED",  # 自制半成品
    "GOODS_SHIPPED",  # 发出商品
    "FINISHED_GOODS",  # 库存商品
)

CLASS_LABELS = {
    "RAW_MATERIAL": "原材料",
    "WIP": "在制品",
    "SEMI_FINISHED": "自制半成品",
    "GOODS_SHIPPED": "发出商品",
    "FINISHED_GOODS": "库存商品",
}

STALE_REASONS = {
    "ECN_LEFTOVER": "ECN变更遗留",
    "PROJECT_CANCELLED": "项目取消",
    "OVER_PURCHASE": "超量采购",
    "QUALITY_HOLD": "品质冻结",
}

DISPOSAL_ADVICE = {
    "TRANSFER_REUSE": "项目间调拨复用",
    "RETURN_SUPPLIER": "退供",
    "DISCOUNT_SALE": "折价变卖",
    "SCRAP": "报废",
}

# 默认可配置计提比例：1–2年 30%、2年以上 100%
DEFAULT_RATES: Dict[str, Decimal] = {
    "0_90": Decimal("0"),
    "91_180": Decimal("0"),
    "181_365": Decimal("0.10"),
    "1_2Y": Decimal("0.30"),
    "OVER_2Y": Decimal("1.00"),
}

METHODS = ("RATE", "NRV", "MAX")
MONEY_Q = Decimal("0.01")
RATE_Q = Decimal("0.0001")
STALE_NO_ISSUE_DAYS = 180


def money(amount: Any) -> Decimal:
    return Decimal(str(amount or 0)).quantize(MONEY_Q, rounding=ROUND_HALF_UP)


def rate_value(amount: Any) -> Decimal:
    n = Decimal(str(amount or 0)).quantize(RATE_Q, rounding=ROUND_HALF_UP)
    if n < 0 or n > 1:
        raise ValueError("计提比例须在 0~1 之间")
    return n


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            default=str,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def period_bounds(period: str) -> Tuple[date, date]:
    try:
        year, month = map(int, period.split("-"))
        if not 2000 <= year <= 2100 or period != f"{year:04d}-{month:02d}":
            raise ValueError
        return get_month_range_by_ym(year, month)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("请选择有效的会计期间 YYYY-MM") from exc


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


def aging_days(inbound: Optional[date], as_of: date) -> int:
    if inbound is None:
        return 0
    days = (as_of - inbound).days
    return max(0, days)


def aging_bucket(days: int) -> str:
    for code, low, high, _ in AGING_BUCKETS:
        if high is None:
            if days >= low:
                return code
        elif low <= days <= high:
            return code
    return "0_90"


def map_inventory_class(raw: Optional[str]) -> str:
    if not raw:
        return "RAW_MATERIAL"
    key = str(raw).strip().upper().replace(" ", "_").replace("-", "_")
    aliases = {
        "RAW": "RAW_MATERIAL",
        "RAW_MATERIAL": "RAW_MATERIAL",
        "原材料": "RAW_MATERIAL",
        "WIP": "WIP",
        "在制品": "WIP",
        "SEMI": "SEMI_FINISHED",
        "SEMI_FINISHED": "SEMI_FINISHED",
        "半成品": "SEMI_FINISHED",
        "自制半成品": "SEMI_FINISHED",
        "GOODS_SHIPPED": "GOODS_SHIPPED",
        "发出商品": "GOODS_SHIPPED",
        "FINISHED": "FINISHED_GOODS",
        "FINISHED_GOODS": "FINISHED_GOODS",
        "成品": "FINISHED_GOODS",
        "库存商品": "FINISHED_GOODS",
        "STANDARD": "RAW_MATERIAL",
        "MECHANICAL": "RAW_MATERIAL",
        "ELECTRICAL": "RAW_MATERIAL",
        "PNEUMATIC": "RAW_MATERIAL",
    }
    # 保留中文别名（未 upper 的原文）
    chinese = {
        "原材料": "RAW_MATERIAL",
        "在制品": "WIP",
        "半成品": "SEMI_FINISHED",
        "自制半成品": "SEMI_FINISHED",
        "发出商品": "GOODS_SHIPPED",
        "成品": "FINISHED_GOODS",
        "库存商品": "FINISHED_GOODS",
    }
    if raw in chinese:
        return chinese[raw]
    return aliases.get(key, "RAW_MATERIAL")


def provision_amount(
    book_cost: Decimal,
    rate: Decimal,
    nrv: Optional[Decimal],
    method: str = "MAX",
) -> Decimal:
    """按政策测算跌价准备。NRV 路径为 max(0, 账面成本 - NRV)。"""
    cost = money(book_cost)
    r = rate_value(rate)
    by_rate = money(cost * r)
    by_nrv = money(0)
    if nrv is not None:
        by_nrv = money(max(Decimal("0"), cost - money(nrv)))
    m = (method or "MAX").upper()
    if m == "RATE":
        return by_rate
    if m == "NRV":
        return by_nrv
    if m == "MAX":
        return max(by_rate, by_nrv)
    raise ValueError(f"不支持的测算方法: {method}")


def infer_stale_reason(
    *,
    aging_bucket_code: str,
    last_issue: Optional[date],
    as_of: date,
    status: Optional[str] = None,
    project_cancelled: bool = False,
    ecn_leftover: bool = False,
) -> Optional[str]:
    """识别呆滞料并返回原因代码；非呆滞返回 None。"""
    if status and str(status).upper() in {"LOCKED", "EXPIRED", "QUALITY_HOLD", "HOLD"}:
        return "QUALITY_HOLD"
    if ecn_leftover:
        return "ECN_LEFTOVER"
    if project_cancelled:
        return "PROJECT_CANCELLED"
    if aging_bucket_code == "OVER_2Y":
        return "OVER_PURCHASE"
    if aging_bucket_code in {"181_365", "1_2Y"}:
        if last_issue is None or (as_of - last_issue).days >= STALE_NO_ISSUE_DAYS:
            return "OVER_PURCHASE"
    return None


def disposal_for(reason: str) -> str:
    return {
        "ECN_LEFTOVER": "TRANSFER_REUSE",
        "PROJECT_CANCELLED": "TRANSFER_REUSE",
        "OVER_PURCHASE": "RETURN_SUPPLIER",
        "QUALITY_HOLD": "SCRAP",
    }.get(reason, "DISCOUNT_SALE")


def default_policy_rows() -> List[Dict[str, Any]]:
    rows = []
    for inv_class in INVENTORY_CLASSES:
        for bucket, rate in DEFAULT_RATES.items():
            rows.append(
                {
                    "inventory_class": inv_class,
                    "aging_bucket": bucket,
                    "rate": rate,
                    "method": "MAX",
                }
            )
    return rows


def summarize_buckets(lines: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summary = {
        code: {
            "aging_bucket": code,
            "label": label,
            "count": 0,
            "book_cost": Decimal("0.00"),
            "provision": Decimal("0.00"),
            "net_amount": Decimal("0.00"),
        }
        for code, _, _, label in AGING_BUCKETS
    }
    for line in lines:
        bucket = line["aging_bucket"]
        if bucket not in summary:
            continue
        row = summary[bucket]
        row["count"] += 1
        row["book_cost"] = money(row["book_cost"] + money(line.get("book_cost")))
        row["provision"] = money(row["provision"] + money(line.get("provision")))
        row["net_amount"] = money(row["net_amount"] + money(line.get("net_amount")))
    return [
        {
            **row,
            "book_cost": str(row["book_cost"]),
            "provision": str(row["provision"]),
            "net_amount": str(row["net_amount"]),
        }
        for code, _, _, _ in AGING_BUCKETS
        for row in [summary[code]]
    ]
