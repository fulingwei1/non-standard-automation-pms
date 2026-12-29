# -*- coding: utf-8 -*-
"""预算编制与版本状态机。"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetLine, EnterpriseBudgetPlan
from app.services.enterprise_budget.audit import write_audit
from app.services.enterprise_budget.constants import (
    ACCOUNT_POOLS,
    PERIOD_TYPES,
    PLAN_ACTIVE,
    PLAN_ARCHIVED,
    PLAN_DRAFT,
    PLAN_PENDING,
    SCOPE_COMPANY,
    SCOPE_DEPARTMENT,
    SCOPE_LEVELS,
)
from app.services.enterprise_budget.errors import (
    EB_INVALID_INPUT,
    EB_INVALID_STATUS,
    EB_NOT_FOUND,
    EB_PLAN_LOCKED,
    EB_TENANT_MISMATCH,
    EnterpriseBudgetError,
)
from app.services.enterprise_budget.money import ZERO, money


def _require_tenant(plan: EnterpriseBudgetPlan, tenant_id: int) -> None:
    if plan.tenant_id != tenant_id:
        raise EnterpriseBudgetError(EB_TENANT_MISMATCH, "租户不匹配")


def get_plan(db: Session, tenant_id: int, plan_id: int) -> EnterpriseBudgetPlan:
    plan = db.query(EnterpriseBudgetPlan).filter(EnterpriseBudgetPlan.id == plan_id).first()
    if not plan:
        raise EnterpriseBudgetError(EB_NOT_FOUND, f"预算编制不存在: {plan_id}")
    _require_tenant(plan, tenant_id)
    return plan


def _next_plan_no(db: Session, tenant_id: int, fiscal_year: int) -> str:
    prefix = f"EBP{fiscal_year}"
    count = (
        db.query(EnterpriseBudgetPlan)
        .filter(
            EnterpriseBudgetPlan.tenant_id == tenant_id,
            EnterpriseBudgetPlan.fiscal_year == fiscal_year,
        )
        .count()
    )
    return f"{prefix}{str(count + 1).zfill(4)}"


def _validate_lines(lines: List[Dict[str, Any]]) -> None:
    if not lines:
        raise EnterpriseBudgetError(EB_INVALID_INPUT, "至少需要一条预算科目行")
    seen = set()
    for item in lines:
        pool = item.get("account_pool")
        period_type = item.get("period_type")
        period_key = item.get("period_key")
        if pool not in ACCOUNT_POOLS:
            raise EnterpriseBudgetError(EB_INVALID_INPUT, f"无效科目池: {pool}")
        if period_type not in PERIOD_TYPES:
            raise EnterpriseBudgetError(EB_INVALID_INPUT, f"无效期间类型: {period_type}")
        if not period_key:
            raise EnterpriseBudgetError(EB_INVALID_INPUT, "period_key 不能为空")
        key = (pool, period_type, period_key)
        if key in seen:
            raise EnterpriseBudgetError(EB_INVALID_INPUT, f"重复科目行: {key}")
        seen.add(key)
        if money(item.get("budget_amount", 0)) < ZERO:
            raise EnterpriseBudgetError(EB_INVALID_INPUT, "预算金额不能为负")


def create_plan(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    fiscal_year: int,
    scope_level: str,
    title: str,
    lines: List[Dict[str, Any]],
    department_id: Optional[int] = None,
    department_name: Optional[str] = None,
    version_label: str = "V1",
    version_no: int = 1,
    remark: Optional[str] = None,
) -> EnterpriseBudgetPlan:
    """创建草稿编制版本。"""
    if scope_level not in SCOPE_LEVELS:
        raise EnterpriseBudgetError(EB_INVALID_INPUT, f"无效编制范围: {scope_level}")
    if scope_level == SCOPE_DEPARTMENT and not department_id:
        raise EnterpriseBudgetError(EB_INVALID_INPUT, "部门级编制必须指定 department_id")
    if scope_level == SCOPE_COMPANY:
        department_id = None
        department_name = None
    _validate_lines(lines)

    plan = EnterpriseBudgetPlan(
        tenant_id=tenant_id,
        plan_no=_next_plan_no(db, tenant_id, fiscal_year),
        fiscal_year=fiscal_year,
        scope_level=scope_level,
        department_id=department_id,
        department_name=department_name,
        version_label=version_label,
        version_no=version_no,
        status=PLAN_DRAFT,
        title=title,
        remark=remark,
        created_by=actor_id,
    )
    db.add(plan)
    db.flush()

    for item in lines:
        db.add(
            EnterpriseBudgetLine(
                tenant_id=tenant_id,
                plan_id=plan.id,
                account_pool=item["account_pool"],
                period_type=item["period_type"],
                period_key=item["period_key"],
                budget_amount=money(item.get("budget_amount", 0)),
                reserved_amount=ZERO,
                actual_amount=ZERO,
                remark=item.get("remark"),
            )
        )
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="PLAN_CREATE",
        entity_type="PLAN",
        entity_id=plan.id,
        actor_id=actor_id,
        detail={"plan_no": plan.plan_no, "version": version_label},
    )
    return plan


def update_draft_lines(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    plan_id: int,
    lines: List[Dict[str, Any]],
) -> EnterpriseBudgetPlan:
    """仅草稿可更新科目行（整体替换）。"""
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != PLAN_DRAFT:
        raise EnterpriseBudgetError(EB_PLAN_LOCKED, "仅草稿状态可编辑科目行")
    _validate_lines(lines)
    db.query(EnterpriseBudgetLine).filter(EnterpriseBudgetLine.plan_id == plan.id).delete()
    for item in lines:
        db.add(
            EnterpriseBudgetLine(
                tenant_id=tenant_id,
                plan_id=plan.id,
                account_pool=item["account_pool"],
                period_type=item["period_type"],
                period_key=item["period_key"],
                budget_amount=money(item.get("budget_amount", 0)),
                reserved_amount=ZERO,
                actual_amount=ZERO,
                remark=item.get("remark"),
            )
        )
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="PLAN_UPDATE_LINES",
        entity_type="PLAN",
        entity_id=plan.id,
        actor_id=actor_id,
        detail={"line_count": len(lines)},
    )
    return plan


def submit_plan(db: Session, *, tenant_id: int, actor_id: int, plan_id: int) -> EnterpriseBudgetPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != PLAN_DRAFT:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅草稿可提交审批")
    if not plan.lines:
        raise EnterpriseBudgetError(EB_INVALID_INPUT, "无科目行不可提交")
    plan.status = PLAN_PENDING
    plan.submitted_by = actor_id
    plan.submitted_at = datetime.now()
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="PLAN_SUBMIT",
        entity_type="PLAN",
        entity_id=plan.id,
        actor_id=actor_id,
    )
    return plan


def approve_plan(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    plan_id: int,
    note: Optional[str] = None,
) -> EnterpriseBudgetPlan:
    """审批生效：同范围旧 ACTIVE 版本归档。"""
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != PLAN_PENDING:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅审批中可批准生效")

    old_q = db.query(EnterpriseBudgetPlan).filter(
        EnterpriseBudgetPlan.tenant_id == tenant_id,
        EnterpriseBudgetPlan.fiscal_year == plan.fiscal_year,
        EnterpriseBudgetPlan.scope_level == plan.scope_level,
        EnterpriseBudgetPlan.status == PLAN_ACTIVE,
        EnterpriseBudgetPlan.id != plan.id,
    )
    if plan.scope_level == SCOPE_DEPARTMENT:
        old_q = old_q.filter(EnterpriseBudgetPlan.department_id == plan.department_id)
    else:
        old_q = old_q.filter(EnterpriseBudgetPlan.department_id.is_(None))

    for old in old_q.all():
        old.status = PLAN_ARCHIVED
        write_audit(
            db,
            tenant_id=tenant_id,
            action="PLAN_ARCHIVE",
            entity_type="PLAN",
            entity_id=old.id,
            actor_id=actor_id,
            detail={"replaced_by": plan.id},
        )

    plan.status = PLAN_ACTIVE
    plan.approved_by = actor_id
    plan.approved_at = datetime.now()
    plan.approval_note = note
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="PLAN_APPROVE",
        entity_type="PLAN",
        entity_id=plan.id,
        actor_id=actor_id,
        detail={"note": note},
    )
    return plan


def reject_plan(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    plan_id: int,
    note: Optional[str] = None,
) -> EnterpriseBudgetPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != PLAN_PENDING:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅审批中可驳回")
    plan.status = PLAN_DRAFT
    plan.approval_note = note
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        action="PLAN_REJECT",
        entity_type="PLAN",
        entity_id=plan.id,
        actor_id=actor_id,
        detail={"note": note},
    )
    return plan


def create_adjustment_version(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    source_plan_id: int,
    title: Optional[str] = None,
) -> EnterpriseBudgetPlan:
    """基于已生效版本创建下一调整版草稿（V2+）。"""
    source = get_plan(db, tenant_id, source_plan_id)
    if source.status != PLAN_ACTIVE:
        raise EnterpriseBudgetError(EB_INVALID_STATUS, "仅可从已生效版本创建调整版")
    next_no = source.version_no + 1
    lines = [
        {
            "account_pool": ln.account_pool,
            "period_type": ln.period_type,
            "period_key": ln.period_key,
            "budget_amount": money(ln.budget_amount),
            "remark": ln.remark,
        }
        for ln in source.lines
    ]
    return create_plan(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        fiscal_year=source.fiscal_year,
        scope_level=source.scope_level,
        title=title or f"{source.title} 调整版",
        lines=lines,
        department_id=source.department_id,
        department_name=source.department_name,
        version_label=f"V{next_no}",
        version_no=next_no,
        remark=f"基于 {source.plan_no} 调整",
    )


def list_plans(
    db: Session,
    tenant_id: int,
    *,
    fiscal_year: Optional[int] = None,
    status: Optional[str] = None,
    scope_level: Optional[str] = None,
) -> List[EnterpriseBudgetPlan]:
    q = db.query(EnterpriseBudgetPlan).filter(EnterpriseBudgetPlan.tenant_id == tenant_id)
    if fiscal_year is not None:
        q = q.filter(EnterpriseBudgetPlan.fiscal_year == fiscal_year)
    if status:
        q = q.filter(EnterpriseBudgetPlan.status == status)
    if scope_level:
        q = q.filter(EnterpriseBudgetPlan.scope_level == scope_level)
    return q.order_by(EnterpriseBudgetPlan.fiscal_year.desc(), EnterpriseBudgetPlan.id.desc()).all()
