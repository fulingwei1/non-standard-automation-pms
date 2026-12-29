# -*- coding: utf-8 -*-
"""研发成本硬隔离常量与工具函数"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, List, Tuple

RD_ACCOUNTS = {"6604", "5301", "6604/5301"}
CONTRACT_ACCOUNTS = "1471/5001"
RECLASS_ACCOUNT_MAP = {
    "CONTRACT_FULFILLMENT": "1471",
    "SELLING": "6601",
    "ADMIN": "6602",
    "MANUFACTURING": "5001",
    "RD_EXPENSE": "6604",
}

BUILTIN_KEYWORDS: List[Tuple[str, str]] = [
    ("售后", "SELLING"),
    ("客诉", "SELLING"),
    ("安装调试", "CONTRACT_FULFILLMENT"),
    ("陪客户", "SELLING"),
    ("发货", "CONTRACT_FULFILLMENT"),
    ("打包", "CONTRACT_FULFILLMENT"),
    ("现场维修", "SELLING"),
    ("商务谈判", "SELLING"),
    ("报价", "SELLING"),
    ("催款", "SELLING"),
    ("日常行政", "ADMIN"),
    ("培训", "ADMIN"),
    ("量产跟线", "MANUFACTURING"),
]


def tenant_filter(query, model, tenant_id: int):
    return query.filter(model.tenant_id == tenant_id)


def to_decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def json_dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def is_rd_account(account: str) -> bool:
    raw = (account or "").strip()
    if raw in RD_ACCOUNTS:
        return True
    parts = {p.strip() for p in raw.replace(",", "/").split("/") if p.strip()}
    return bool(parts & {"6604", "5301"})
