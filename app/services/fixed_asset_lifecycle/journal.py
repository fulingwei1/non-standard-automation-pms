# -*- coding: utf-8 -*-
"""账务处理分录建议（JSON 字符串）。"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Dict, List


def _amt(value: Decimal | None) -> str:
    return f"{Decimal(value or 0):.2f}"


def entries_to_json(entries: List[Dict[str, Any]], memo: str) -> str:
    return json.dumps(
        {"memo": memo, "entries": entries},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def depreciation_journal(period: str, total: Decimal) -> str:
    return entries_to_json(
        [
            {
                "side": "DR",
                "account": "管理费用-折旧费",
                "amount": _amt(total),
            },
            {
                "side": "CR",
                "account": "累计折旧",
                "amount": _amt(total),
            },
        ],
        f"{period} 固定资产月度折旧计提",
    )


def disposal_journal(
    disposal_type: str,
    original: Decimal,
    accum: Decimal,
    impairment: Decimal,
    nbv: Decimal,
    proceeds: Decimal,
    gain_or_loss: Decimal,
) -> str:
    entries: List[Dict[str, Any]] = [
        {"side": "DR", "account": "累计折旧", "amount": _amt(accum)},
    ]
    if impairment > 0:
        entries.append(
            {"side": "DR", "account": "固定资产减值准备", "amount": _amt(impairment)}
        )
    if proceeds > 0:
        entries.append(
            {"side": "DR", "account": "银行存款", "amount": _amt(proceeds)}
        )
    if gain_or_loss > 0:
        entries.append(
            {
                "side": "DR",
                "account": "资产处置损益",
                "amount": _amt(gain_or_loss),
            }
        )
    entries.append({"side": "CR", "account": "固定资产", "amount": _amt(original)})
    if gain_or_loss < 0:
        entries.append(
            {
                "side": "CR",
                "account": "资产处置损益",
                "amount": _amt(abs(gain_or_loss)),
            }
        )
    return entries_to_json(entries, f"固定资产{disposal_type}处置入账")


def conversion_journal(
    path: str,
    before_cost: Decimal,
    before_accum: Decimal,
    before_nbv: Decimal,
    after_account: str,
    after_value: Decimal,
    sales_revenue: Decimal | None = None,
    cogs: Decimal | None = None,
) -> str:
    if path == "PROTOTYPE_TO_FIXED_ASSET":
        entries = [
            {"side": "DR", "account": after_account, "amount": _amt(after_value)},
            {
                "side": "CR",
                "account": "研发支出/样机成本",
                "amount": _amt(before_nbv),
            },
        ]
        memo = "样机转固定资产（长期自用/展厅演示）"
    elif path == "PROTOTYPE_TO_LONG_TERM_PREPAID":
        entries = [
            {"side": "DR", "account": after_account, "amount": _amt(after_value)},
            {
                "side": "CR",
                "account": "研发支出/样机成本",
                "amount": _amt(before_nbv),
            },
        ]
        memo = "样机转长期待摊费用（ZG-019）"
    elif path == "PROTOTYPE_TO_INVENTORY_SALES":
        rev = sales_revenue or Decimal("0")
        cost = cogs if cogs is not None else before_nbv
        entries = [
            {"side": "DR", "account": "银行存款/应收账款", "amount": _amt(rev)},
            {"side": "CR", "account": "主营业务收入", "amount": _amt(rev)},
            {"side": "DR", "account": "主营业务成本", "amount": _amt(cost)},
            {
                "side": "CR",
                "account": "研发支出/样机成本",
                "amount": _amt(before_nbv),
            },
        ]
        memo = "样机转销售确认收入并结转成本（ZG-148）"
    elif path == "INVENTORY_TO_FIXED_ASSET":
        entries = [
            {"side": "DR", "account": after_account, "amount": _amt(after_value)},
            {"side": "CR", "account": "库存商品", "amount": _amt(before_nbv)},
        ]
        memo = "存货转自用固定资产（内部领用转固，不确认收入）"
    else:
        entries = [
            {"side": "DR", "account": after_account, "amount": _amt(after_value)},
            {
                "side": "CR",
                "account": "待结转成本",
                "amount": _amt(before_cost - before_accum),
            },
        ]
        memo = f"用途转换 {path}"
    return entries_to_json(entries, memo)
