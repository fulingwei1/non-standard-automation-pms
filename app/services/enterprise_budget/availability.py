# -*- coding: utf-8 -*-
"""预算可用性校验与红黄灯信号。"""

from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetLine, EnterpriseBudgetThreshold
from app.services.enterprise_budget.constants import (
    DEFAULT_RED_PCT,
    DEFAULT_YELLOW_PCT,
    SIGNAL_GREEN,
    SIGNAL_RED,
    SIGNAL_YELLOW,
)
from app.services.enterprise_budget.errors import (
    EB_BUDGET_HARD_BLOCK,
    EB_INSUFFICIENT_AVAILABLE,
    EB_NOT_FOUND,
    EB_TENANT_MISMATCH,
    EnterpriseBudgetError,
)
from app.services.enterprise_budget.money import available, execution_rate, money


def get_or_create_threshold(db: Session, tenant_id: int) -> EnterpriseBudgetThreshold:
    """获取或创建租户默认阈值。"""
    row = (
        db.query(EnterpriseBudgetThreshold)
        .filter(
            EnterpriseBudgetThreshold.tenant_id == tenant_id,
            EnterpriseBudgetThreshold.is_active.is_(True),
        )
        .first()
    )
    if row:
        return row
    row = EnterpriseBudgetThreshold(
        tenant_id=tenant_id,
        yellow_pct=DEFAULT_YELLOW_PCT,
        red_pct=DEFAULT_RED_PCT,
        hard_block=True,
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def update_threshold(
    db: Session,
    tenant_id: int,
    *,
    yellow_pct: Optional[Decimal] = None,
    red_pct: Optional[Decimal] = None,
    hard_block: Optional[bool] = None,
) -> EnterpriseBudgetThreshold:
    """更新租户阈值。"""
    row = get_or_create_threshold(db, tenant_id)
    if yellow_pct is not None:
        row.yellow_pct = money(yellow_pct)
    if red_pct is not None:
        row.red_pct = money(red_pct)
    if hard_block is not None:
        row.hard_block = hard_block
    db.flush()
    return row


def get_line(db: Session, tenant_id: int, line_id: int) -> EnterpriseBudgetLine:
    """按租户加载科目行。"""
    line = db.query(EnterpriseBudgetLine).filter(EnterpriseBudgetLine.id == line_id).first()
    if not line:
        raise EnterpriseBudgetError(EB_NOT_FOUND, f"预算科目行不存在: {line_id}")
    if line.tenant_id != tenant_id:
        raise EnterpriseBudgetError(EB_TENANT_MISMATCH, "租户不匹配")
    return line


def line_snapshot(line: EnterpriseBudgetLine, threshold: EnterpriseBudgetThreshold) -> Dict[str, Any]:
    """科目行执行快照。"""
    avail = available(line.budget_amount, line.reserved_amount, line.actual_amount)
    rate = execution_rate(line.budget_amount, line.reserved_amount, line.actual_amount)
    signal = resolve_signal(rate, threshold.yellow_pct, threshold.red_pct)
    return {
        "line_id": line.id,
        "account_pool": line.account_pool,
        "period_type": line.period_type,
        "period_key": line.period_key,
        "budget_amount": money(line.budget_amount),
        "reserved_amount": money(line.reserved_amount),
        "actual_amount": money(line.actual_amount),
        "available_amount": avail,
        "execution_rate": rate,
        "signal": signal,
        "yellow_pct": money(threshold.yellow_pct),
        "red_pct": money(threshold.red_pct),
        "hard_block": bool(threshold.hard_block),
    }


def resolve_signal(rate: Decimal, yellow_pct: Decimal, red_pct: Decimal) -> str:
    """根据执行率返回红黄绿信号。"""
    r = money(rate)
    if r >= money(red_pct):
        return SIGNAL_RED
    if r >= money(yellow_pct):
        return SIGNAL_YELLOW
    return SIGNAL_GREEN


def check_availability(
    db: Session,
    tenant_id: int,
    line_id: int,
    request_amount: Decimal,
    *,
    enforce_hard_block: bool = True,
) -> Dict[str, Any]:
    """统一预算可用性校验。

    超可用余额 → EB_INSUFFICIENT_AVAILABLE；
    开启硬控且执行率将达红灯 → EB_BUDGET_HARD_BLOCK。
    """
    line = get_line(db, tenant_id, line_id)
    threshold = get_or_create_threshold(db, tenant_id)
    snap = line_snapshot(line, threshold)
    amount = money(request_amount)
    if amount <= money(0):
        raise EnterpriseBudgetError(EB_INSUFFICIENT_AVAILABLE, "申请金额必须大于0")

    remaining = snap["available_amount"]
    if amount > remaining:
        raise EnterpriseBudgetError(
            EB_INSUFFICIENT_AVAILABLE,
            f"可用余额不足，剩余 {remaining}",
            remaining=remaining,
            extra={"line_id": line_id, "request_amount": str(amount)},
        )

    projected_reserved = money(line.reserved_amount) + amount
    projected_rate = execution_rate(line.budget_amount, projected_reserved, line.actual_amount)
    # 硬控：预计执行率超过红灯阈值时拦截（等于阈值仍允许，信号已为红灯）
    if (
        enforce_hard_block
        and threshold.hard_block
        and projected_rate > money(threshold.red_pct)
    ):
        raise EnterpriseBudgetError(
            EB_BUDGET_HARD_BLOCK,
            f"超预算硬拦截：预计执行率 {projected_rate}% > 红灯阈值 {money(threshold.red_pct)}%",
            remaining=remaining,
            extra={
                "line_id": line_id,
                "projected_rate": str(projected_rate),
                "red_pct": str(money(threshold.red_pct)),
            },
        )

    snap["request_amount"] = amount
    snap["projected_rate"] = projected_rate
    snap["allowed"] = True
    return snap
