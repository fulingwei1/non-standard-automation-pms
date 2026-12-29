# -*- coding: utf-8 -*-
"""预算调剂/追加审批闭环（原子更新 + 审计）。"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetAdjustment, EnterpriseBudgetPlan
from app.services.enterprise_budget import availability
from app.services.enterprise_budget.audit import write_audit
from app.services.enterprise_budget.constants import (
    ADJ_APPROVED,
    ADJ_CROSS_ACCOUNT,
    ADJ_CROSS_DEPT,
    ADJ_DRAFT,
    ADJ_PENDING,
    ADJ_REJECTED,
    ADJ_SUPPLEMENT,
    ADJ_TYPES,
    PLAN_ACTIVE,
)
from app.services.enterprise_budget.errors import (
    EB_ADJUSTMENT_INVALID,
    EB_INVALID_STATUS,
    EB_NOT_FOUND,
    EB_TENANT_MISMATCH,
    EnterpriseBudgetError,
)
from app.services.enterprise_budget.money import ZERO, money


def _get_adj(db: Session, tenant_id: int, adj_id: int) -> EnterpriseBudgetAdjustment:
    row = (
        db.query(EnterpriseBudgetAdjustment)
        .filter(EnterpriseBudgetAdjustment.id == adj_id)
        .first()
    )
    if not row:
        raise EnterpriseBudgetError(EB_NOT_FOUND, f"调剂申请不存在: {adj_id}")
    if row.tenant_id != tenant_id:
        raise EnterpriseBudgetError(EB_TENANT_MISMATCH, "租户不匹配")
    return row


def _next_adj_no(db: Session, tenant_id: int, fiscal_year: int) -> str:
    count = (
        db.query(EnterpriseBudgetAdjustment)
        .filter(
            EnterpriseBudgetAdjustment.tenant_id == tenant_id,
            EnterpriseBudgetAdjustment.fiscal_year == fiscal_year,
        )
        .count()
    )
    return f"EBA{fiscal_year}{str(count + 1).zfill(4)}"


def _assert_active_line(line) -> None:
    plan = line.plan
    if not isinstance(plan, EnterpriseBudgetPlan) or plan.status != PLAN_ACTIVE:
        raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "调剂目标必须属于已生效预算")


def create_adjustment(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    adjustment_type: str,
    fiscal_year: int,
    to_line_id: int,
    amount: Decimal,
    reason: str,
    from_line_id: Optional[int] = None,
) -> EnterpriseBudgetAdjustment:
    """创建调剂/追加草稿。"""
    if adjustment_type not in ADJ_TYPES:
        raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, f"无效调剂类型: {adjustment_type}")
    amt = money(amount)
    if amt <= ZERO:
        raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "金额必须大于0")
    if not reason:
        raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "申请原因不能为空")

    to_line = availability.get_line(db, tenant_id, to_line_id)
    _assert_active_line(to_line)

    from_line = None
    if adjustment_type == ADJ_SUPPLEMENT:
        from_line_id = None
    else:
        if not from_line_id:
            raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "调剂必须指定 from_line_id")
        from_line = availability.get_line(db, tenant_id, from_line_id)
        _assert_active_line(from_line)
        if from_line.id == to_line.id:
            raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "调出与调入不能相同")
        if adjustment_type == ADJ_CROSS_ACCOUNT:
            if from_line.plan_id != to_line.plan_id:
                raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "同部门跨科目须在同一编制版本内")
            if from_line.account_pool == to_line.account_pool:
                raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "跨科目调剂科目池须不同")
        if adjustment_type == ADJ_CROSS_DEPT:
            if from_line.plan.department_id == to_line.plan.department_id:
                raise EnterpriseBudgetError(EB_ADJUSTMENT_INVALID, "跨部门调剂部门须不同")

    row = EnterpriseBudgetAdjustment(
        tenant_id=tenant_id,
        adjustment_no=_next_adj_no(db, tenant_id, fiscal_year),
        adjustment_type=adjustment_type,
        fiscal_year=fiscal_year,
        from_line_id=from_line.id if from_line else None,
        to_line_id=to_line.id,
        amount=amt,
        status=ADJ_DRAFT,
        reason=reason,
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="ADJ_CREATE",
        entity_type="ADJUSTMENT",
        entity_id=row.id,
        actor_id=actor_id,
        detail={"type": adjustment_type, "amount": str(amt)},
    )
    return row


def submit_adjustment(
    db: Session, *, tenant_id: int, actor_id: int, adjustment_id: int
) -> EnterpriseBudgetAdjustment:
    row = _get_adj(db, tenant_id, adjustment_id)
    if row.status != ADJ_DRAFT:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅草稿可提交")
    row.status = ADJ_PENDING
    row.submitted_at = datetime.now()
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="ADJ_SUBMIT",
        entity_type="ADJUSTMENT",
        entity_id=row.id,
        actor_id=actor_id,
    )
    return row


def approve_adjustment(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    adjustment_id: int,
    note: Optional[str] = None,
) -> EnterpriseBudgetAdjustment:
    """审批通过：原子更新额度并写审计。"""
    row = _get_adj(db, tenant_id, adjustment_id)
    if row.status != ADJ_PENDING:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅审批中可批准")

    amt = money(row.amount)
    to_line = availability.get_line(db, tenant_id, row.to_line_id)
    _assert_active_line(to_line)

    if row.adjustment_type != ADJ_SUPPLEMENT:
        from_line = availability.get_line(db, tenant_id, row.from_line_id)
        _assert_active_line(from_line)
        avail = money(from_line.budget_amount) - money(from_line.reserved_amount) - money(
            from_line.actual_amount
        )
        if amt > avail:
            raise EnterpriseBudgetError(
                EB_ADJUSTMENT_INVALID,
                f"调出科目可用额度不足，剩余 {avail}",
            )
        from_line.budget_amount = money(from_line.budget_amount) - amt

    to_line.budget_amount = money(to_line.budget_amount) + amt
    row.status = ADJ_APPROVED
    row.approved_by = actor_id
    row.approved_at = datetime.now()
    row.approval_note = note
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="ADJ_APPROVE",
        entity_type="ADJUSTMENT",
        entity_id=row.id,
        actor_id=actor_id,
        detail={
            "type": row.adjustment_type,
            "amount": str(amt),
            "from_line_id": row.from_line_id,
            "to_line_id": row.to_line_id,
            "note": note,
        },
    )
    return row


def reject_adjustment(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    adjustment_id: int,
    note: Optional[str] = None,
) -> EnterpriseBudgetAdjustment:
    row = _get_adj(db, tenant_id, adjustment_id)
    if row.status != ADJ_PENDING:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅审批中可驳回")
    row.status = ADJ_REJECTED
    row.approved_by = actor_id
    row.approved_at = datetime.now()
    row.approval_note = note
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="ADJ_REJECT",
        entity_type="ADJUSTMENT",
        entity_id=row.id,
        actor_id=actor_id,
        detail={"note": note},
    )
    return row


def list_adjustments(
    db: Session,
    tenant_id: int,
    *,
    fiscal_year: Optional[int] = None,
    status: Optional[str] = None,
) -> List[EnterpriseBudgetAdjustment]:
    q = db.query(EnterpriseBudgetAdjustment).filter(
        EnterpriseBudgetAdjustment.tenant_id == tenant_id
    )
    if fiscal_year is not None:
        q = q.filter(EnterpriseBudgetAdjustment.fiscal_year == fiscal_year)
    if status:
        q = q.filter(EnterpriseBudgetAdjustment.status == status)
    return q.order_by(EnterpriseBudgetAdjustment.id.desc()).all()
