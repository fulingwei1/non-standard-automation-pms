# -*- coding: utf-8 -*-
"""旧料处置净损益与终验费用切分口径。"""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.services.project_final_acceptance_guard import is_project_id_finally_accepted

# 处置方式（含历史兼容）
DISP_CONTINUE_USE = "CONTINUE_USE"
DISP_REWORK = "REWORK"
DISP_SCRAP = "SCRAP"
DISP_RETURN = "RETURN"
DISP_RETURN_TO_SUPPLIER = "RETURN_TO_SUPPLIER"
DISP_TRANSFER_PROJECT = "TRANSFER_PROJECT"
DISP_PENDING = "PENDING"

VALID_DISPOSITIONS = frozenset(
    {
        DISP_CONTINUE_USE,
        DISP_REWORK,
        DISP_SCRAP,
        DISP_RETURN,
        DISP_RETURN_TO_SUPPLIER,
        DISP_TRANSFER_PROJECT,
        DISP_PENDING,
    }
)

# 费用归集口径
BUCKET_PROJECT_COGS = "PROJECT_COGS"
BUCKET_AFTER_SALES = "AFTER_SALES_EXPENSE"
BUCKET_PERIOD = "PERIOD_EXPENSE"


def normalize_disposition(disposition: str) -> str:
    """统一处置码：RETURN → RETURN_TO_SUPPLIER。"""
    code = (disposition or "").strip().upper()
    if code == DISP_RETURN:
        return DISP_RETURN_TO_SUPPLIER
    return code


def resolve_cost_bucket(db: Session, project_id: Optional[int]) -> str:
    """终验后旧料损益/返工费不得计入主营成本，切入售后/期间费用。"""
    if project_id and is_project_id_finally_accepted(db, project_id):
        return BUCKET_AFTER_SALES
    return BUCKET_PROJECT_COGS


def calculate_net_pnl(
    *,
    disposition: str,
    quantity: Decimal,
    unit_price: Decimal,
    residual_value: Decimal = Decimal("0"),
    rework_cost: Decimal = Decimal("0"),
    return_credit: Decimal = Decimal("0"),
    disposition_cost: Decimal = Decimal("0"),
) -> Decimal:
    """计算净损益（正数表示损失/成本，负数表示冲减收益）。

    - SCRAP: 账面价值 - 残值 + 处置费用
    - REWORK: 返工费（或 disposition_cost）
    - RETURN_TO_SUPPLIER: 账面价值 - 退货冲减额 + 处置费用
    - TRANSFER_PROJECT: 账面价值转移（净损益按残值冲减，默认 0 损失）
    - CONTINUE_USE: 0
    """
    qty = Decimal(str(quantity or 0))
    price = Decimal(str(unit_price or 0))
    book = (qty * price).quantize(Decimal("0.01"))
    residual = Decimal(str(residual_value or 0))
    rework = Decimal(str(rework_cost or 0)) or Decimal(str(disposition_cost or 0))
    credit = Decimal(str(return_credit or 0))
    extra = Decimal(str(disposition_cost or 0))
    code = normalize_disposition(disposition)

    if code == DISP_SCRAP:
        return (book - residual + extra).quantize(Decimal("0.01"))
    if code == DISP_REWORK:
        return rework.quantize(Decimal("0.01"))
    if code == DISP_RETURN_TO_SUPPLIER:
        # 退货冲减后的净损失（运费等计入 disposition_cost）
        return (book - credit + extra).quantize(Decimal("0.01"))
    if code == DISP_TRANSFER_PROJECT:
        # 跨项目挪用：资产再分配，默认净损益为 0（残值仅作参考）
        return Decimal("0.00")
    return Decimal("0.00")


def map_disposition_to_cost_type(disposition: str) -> str:
    """映射到 EcnCostRecord.cost_type。"""
    code = normalize_disposition(disposition)
    if code == DISP_SCRAP:
        return "SCRAP"
    if code == DISP_REWORK:
        return "REWORK"
    if code == DISP_RETURN_TO_SUPPLIER:
        return "CLAIM"
    if code == DISP_TRANSFER_PROJECT:
        return "ADMIN"
    return "ADMIN"
