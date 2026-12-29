# -*- coding: utf-8 -*-
"""ECN 联动影响评估 — 纯计算与常量（无 DB 副作用）"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from app.models.ecn.linked_impact import (
    DISPOSITION_CUSTOMER,
    DISPOSITION_RETURN,
    DISPOSITION_SCRAP,
    DISPOSITION_TRANSFER,
)

DEFAULT_HOURLY_RATE = Decimal("150")
DEFAULT_COST_THRESHOLD = Decimal("10000")
DEFAULT_SCHEDULE_THRESHOLD_DAYS = 7

CHANGE_ORIGIN_LABELS = {
    "CUSTOMER_REQUIREMENT": "客户需求变更",
    "DESIGN_OPTIMIZATION": "设计优化",
    "MATERIAL_SUBSTITUTION": "物料替代",
    "FIELD_REWORK": "现场调试返工",
}

# F05 责任归属
RESPONSIBILITY_LABELS = {
    "CUSTOMER_REQUEST": "客户需求变更",
    "DESIGN_ERROR": "内部设计失误",
    "SUPPLIER_CHANGE": "供应链替代",
    "SITE_CONDITION": "现场条件变化",
    # 兼容旧值
    "CUSTOMER": "客户需求变更",
    "INTERNAL_DESIGN": "内部设计失误",
    "INTERNAL_PROCESS": "内部工艺失误",
    "SUPPLIER": "供应链替代",
    "SHARED": "共担",
}

DISPOSITION_LABELS = {
    DISPOSITION_RETURN: "退供应商",
    DISPOSITION_TRANSFER: "通用件转库",
    DISPOSITION_SCRAP: "项目报废",
    DISPOSITION_CUSTOMER: "客户买单",
}

ACTIVE_PO_STATUSES = ("APPROVED", "ORDERED", "PARTIAL_RECEIVED", "IN_TRANSIT")


def to_decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def to_float(value: Any) -> float:
    return float(to_decimal(value))


def suggest_disposition(
    *,
    claimable_to_customer: bool,
    in_transit_qty: Decimal,
    ordered_qty: Decimal,
    is_standard_part: bool,
) -> str:
    """按库存/采购状态给出呆滞料处置建议。"""
    if claimable_to_customer:
        return DISPOSITION_CUSTOMER
    if in_transit_qty > 0 or ordered_qty > 0:
        return DISPOSITION_RETURN
    if is_standard_part:
        return DISPOSITION_TRANSFER
    return DISPOSITION_SCRAP


def calculate_material_cost_deltas(
    materials: List[Any],
    price_lookup: Dict[int, Decimal],
) -> Dict[str, Decimal]:
    """根据 BOM 变更明细计算新增/扣减物料成本。"""
    added = Decimal("0")
    deducted = Decimal("0")
    for mat in materials:
        change_type = (getattr(mat, "change_type", None) or "").upper()
        material_id = getattr(mat, "material_id", None)
        unit_price = price_lookup.get(material_id, Decimal("0"))
        if unit_price <= 0:
            cost_impact = to_decimal(getattr(mat, "cost_impact", 0))
            if cost_impact > 0:
                added += cost_impact
            elif cost_impact < 0:
                deducted += abs(cost_impact)
            continue

        old_qty = to_decimal(getattr(mat, "old_quantity", 0))
        new_qty = to_decimal(getattr(mat, "new_quantity", 0))

        if change_type in ("ADD", "CREATE"):
            added += new_qty * unit_price
        elif change_type in ("DELETE", "REMOVE"):
            deducted += old_qty * unit_price
        elif change_type == "REPLACE":
            added += new_qty * unit_price
            deducted += old_qty * unit_price
        elif change_type in ("MODIFY", "UPDATE", "QTY_CHANGE"):
            delta = new_qty - old_qty
            if delta > 0:
                added += delta * unit_price
            elif delta < 0:
                deducted += abs(delta) * unit_price
        else:
            cost_impact = to_decimal(getattr(mat, "cost_impact", 0))
            if cost_impact > 0:
                added += cost_impact
            elif cost_impact < 0:
                deducted += abs(cost_impact)

    return {"added": added, "deducted": deducted}


def calculate_margin_impact_pct(
    net_cost_change: Decimal,
    contract_amount: Decimal,
    budget_amount: Decimal,
) -> Decimal:
    """净成本变化对毛利率的百分点影响（合同金额优先，否则用预算）。"""
    base = contract_amount if contract_amount > 0 else budget_amount
    if base <= 0:
        return Decimal("0")
    return (-net_cost_change / base * Decimal("100")).quantize(Decimal("0.0001"))


def evaluate_escalation(
    *,
    net_cost_change: Decimal,
    schedule_impact_days: int,
    cost_threshold: Decimal,
    schedule_threshold_days: int,
    claimable_to_customer: bool,
    has_signed_visa: bool,
) -> Tuple[bool, List[str]]:
    """超阈值或可追款但未签证时标记升级审批。"""
    reasons: List[str] = []
    if net_cost_change > cost_threshold:
        reasons.append(
            f"净成本增加 {to_float(net_cost_change):.2f} 超过阈值 {to_float(cost_threshold):.2f}"
        )
    if schedule_impact_days > schedule_threshold_days:
        reasons.append(
            f"交期延误 {schedule_impact_days} 天超过阈值 {schedule_threshold_days} 天"
        )
    if claimable_to_customer and not has_signed_visa and net_cost_change > 0:
        reasons.append("变更可向客户追款但尚未取得客户书面签证")
    return (len(reasons) > 0, reasons)


def resolve_unit_price(material: Optional[Any], affected: Any) -> Decimal:
    if material is not None:
        price = to_decimal(getattr(material, "last_price", 0) or 0) or to_decimal(
            getattr(material, "standard_price", 0) or 0
        )
        if price > 0:
            return price
    qty = to_decimal(
        getattr(affected, "old_quantity", 0) or getattr(affected, "new_quantity", 0) or 0
    )
    cost = to_decimal(getattr(affected, "cost_impact", 0))
    if qty > 0 and cost != 0:
        return abs(cost) / qty
    return Decimal("0")


def obsolete_risk_level(obsolete_cost: Decimal) -> str:
    if obsolete_cost >= 50000:
        return "CRITICAL"
    if obsolete_cost >= 10000:
        return "HIGH"
    if obsolete_cost >= 1000:
        return "MEDIUM"
    return "LOW"
