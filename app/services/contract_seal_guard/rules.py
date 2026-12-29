# -*- coding: utf-8 -*-
"""会签触发规则与哈希工具（对齐电子存证实践：内容摘要 + 时间戳固化）。"""

from __future__ import annotations

import base64
import hashlib
from decimal import Decimal
from typing import List, Tuple

# 低毛利阈值（百分比）与超额金额阈值：触发总经理终审升级
LOW_MARGIN_PCT = Decimal("15")
HIGH_AMOUNT = Decimal("500000")

# 用印后双签扫描件回传天数
DEFAULT_DUAL_SIGN_DAYS = 15

SEAL_TYPES = ("COMPANY", "CONTRACT", "FINANCE", "LEGAL_REP")
FILE_TYPES = ("CONTRACT_BODY", "DUAL_SIGN_SCAN", "ACCEPTANCE")
NODE_LABELS = {
    "TECH_ENGINEERING": "技术/工程评审",
    "MARGIN_FINANCE": "毛利与财务评审",
    "LEGAL_RISK": "法务风控评审",
    "GM_FINAL": "总经理终审",
}

# 基础必过节点（顺序）
BASE_NODES: List[Tuple[str, int]] = [
    ("TECH_ENGINEERING", 1),
    ("MARGIN_FINANCE", 2),
    ("LEGAL_RISK", 3),
]


def needs_gm_upgrade(
    amount: Decimal,
    gross_margin_pct: Decimal | None,
    is_non_standard: bool,
) -> bool:
    """低毛利、超额或非标定制自动升级总经理终审。"""
    if is_non_standard:
        return True
    if amount >= HIGH_AMOUNT:
        return True
    if gross_margin_pct is not None and gross_margin_pct < LOW_MARGIN_PCT:
        return True
    return False


def build_node_plan(
    amount: Decimal,
    gross_margin_pct: Decimal | None,
    is_non_standard: bool,
) -> List[dict]:
    """按金额/毛利率/非标生成会签节点计划。"""
    plan = [
        {
            "node_type": node_type,
            "sequence": seq,
            "required": True,
            "auto_upgraded": False,
        }
        for node_type, seq in BASE_NODES
    ]
    if needs_gm_upgrade(amount, gross_margin_pct, is_non_standard):
        plan.append(
            {
                "node_type": "GM_FINAL",
                "sequence": 4,
                "required": True,
                "auto_upgraded": True,
            }
        )
    return plan


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode_content(
    content_base64: str | None = None,
    content_text: str | None = None,
) -> bytes:
    if content_base64:
        return base64.b64decode(content_base64)
    if content_text is not None:
        return content_text.encode("utf-8")
    raise ValueError("content_base64 或 content_text 必须提供其一")


def next_serial(prefix: str, tenant_id: int, seq: int) -> str:
    return f"{prefix}{tenant_id:04d}{seq:06d}"
