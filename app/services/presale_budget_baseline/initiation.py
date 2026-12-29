# -*- coding: utf-8 -*-
"""立项分项预算核定与锁定（不覆盖售前估算快照）。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.presale_budget_snapshot import ProjectPresaleBudgetSnapshot
from app.models.project import Project
from app.services.presale_budget_baseline.categories import (
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    money,
)


def get_project_snapshot(
    db: Session, *, project_id: int, tenant_id: Optional[int]
) -> Optional[ProjectPresaleBudgetSnapshot]:
    query = db.query(ProjectPresaleBudgetSnapshot).filter(
        ProjectPresaleBudgetSnapshot.project_id == project_id
    )
    if tenant_id is not None:
        query = query.filter(ProjectPresaleBudgetSnapshot.tenant_id == tenant_id)
    return query.first()


def get_initiation_budget(
    db: Session, *, project_id: int, tenant_id: Optional[int] = None
) -> Optional[ProjectBudget]:
    """优先返回已锁定的立项基线；否则返回关联售前快照的 INITIAL 草稿。"""
    query = db.query(ProjectBudget).filter(ProjectBudget.project_id == project_id)
    if tenant_id is not None:
        query = query.filter(
            (ProjectBudget.tenant_id == tenant_id) | (ProjectBudget.tenant_id.is_(None))
        )

    locked = (
        query.filter(ProjectBudget.is_initiation_baseline.is_(True))
        .order_by(ProjectBudget.id.desc())
        .first()
    )
    if locked:
        return locked

    seeded = (
        query.filter(
            ProjectBudget.budget_type == "INITIAL",
            ProjectBudget.presale_snapshot_id.isnot(None),
        )
        .order_by(ProjectBudget.id.desc())
        .first()
    )
    if seeded:
        return seeded

    approved = (
        query.filter(
            ProjectBudget.budget_type == "INITIAL",
            ProjectBudget.status == "APPROVED",
            ProjectBudget.is_active.is_(True),
        )
        .order_by(ProjectBudget.id.desc())
        .first()
    )
    return approved


def adjust_initiation_items(
    db: Session,
    *,
    budget: ProjectBudget,
    items: List[Dict[str, Any]],
    user: Any,
) -> ProjectBudget:
    """调整立项预算明细金额；禁止改动售前快照。"""
    if budget.is_initiation_baseline:
        raise HTTPException(400, "立项预算基线已锁定，不能再调整")
    if budget.status not in ("DRAFT", "REJECTED"):
        raise HTTPException(400, "只能调整草稿或已驳回的立项预算")

    snapshot_id = budget.presale_snapshot_id
    if snapshot_id:
        snapshot = db.query(ProjectPresaleBudgetSnapshot).filter(
            ProjectPresaleBudgetSnapshot.id == snapshot_id
        ).first()
        if snapshot and snapshot.status != "FROZEN":
            raise HTTPException(400, "售前估算快照状态异常")

    by_category = {row.cost_category: row for row in budget.items}
    seen = set()
    for payload in items:
        code = payload.get("cost_category")
        if code not in CATEGORY_LABELS:
            raise HTTPException(400, f"无效成本类别: {code}")
        if code in seen:
            raise HTTPException(400, f"成本类别重复: {code}")
        seen.add(code)
        amount = money(payload.get("budget_amount"))
        if amount < 0:
            raise HTTPException(400, "预算金额不能为负")
        row = by_category.get(code)
        if row is None:
            next_no = max((r.item_no for r in budget.items), default=0) + 1
            row = ProjectBudgetItem(
                tenant_id=budget.tenant_id,
                budget_id=budget.id,
                item_no=next_no,
                cost_category=code,
                cost_item=CATEGORY_LABELS[code],
                description=payload.get("description")
                or f"立项核定 · {CATEGORY_LABELS[code]}",
                budget_amount=amount,
                remark=payload.get("remark") or "立项核定新增",
            )
            db.add(row)
            budget.items.append(row)
            by_category[code] = row
        else:
            row.budget_amount = amount
            if payload.get("description") is not None:
                row.description = payload.get("description")
            if payload.get("remark") is not None:
                row.remark = payload.get("remark")
            db.add(row)

    total = sum((money(r.budget_amount) for r in budget.items), Decimal("0.00"))
    budget.total_amount = total
    budget.budget_breakdown = {
        r.cost_category: float(money(r.budget_amount)) for r in budget.items
    }
    budget.status = "DRAFT"
    budget.remark = (budget.remark or "") + f"\n[{datetime.now().isoformat()}] 立项核定调整 by={user.id}"
    db.add(budget)
    db.flush()
    return budget


def lock_initiation_baseline(
    db: Session,
    *,
    budget: ProjectBudget,
    project: Project,
    user: Any,
    note: Optional[str] = None,
) -> ProjectBudget:
    """锁定立项预算基线；不修改售前快照金额。"""
    if budget.project_id != project.id:
        raise HTTPException(400, "预算与项目不匹配")
    if budget.is_initiation_baseline:
        return budget
    if budget.status not in ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED"):
        raise HTTPException(400, "当前预算状态不可锁定为立项基线")

    # 同项目仅允许一条立项基线
    others = (
        db.query(ProjectBudget)
        .filter(
            ProjectBudget.project_id == project.id,
            ProjectBudget.id != budget.id,
            ProjectBudget.is_initiation_baseline.is_(True),
        )
        .all()
    )
    for other in others:
        other.is_initiation_baseline = False
        other.is_active = False
        db.add(other)

    now = datetime.now()
    budget.status = "APPROVED"
    budget.is_active = True
    budget.is_initiation_baseline = True
    budget.initiation_locked_at = now
    budget.initiation_locked_by = user.id
    budget.approved_at = now
    budget.approved_by = user.id
    budget.approval_note = note or "立项预算基线锁定"
    budget.effective_date = budget.effective_date or date.today()
    if budget.items:
        budget.total_amount = sum(
            (money(r.budget_amount) for r in budget.items), Decimal("0.00")
        )
        budget.budget_breakdown = {
            code: float(
                money(
                    next(
                        (
                            r.budget_amount
                            for r in budget.items
                            if r.cost_category == code
                        ),
                        0,
                    )
                )
            )
            for code in CATEGORY_ORDER
            if any(r.cost_category == code for r in budget.items)
        }
    project.budget_amount = budget.total_amount
    db.add(budget)
    db.add(project)
    db.flush()
    return budget


def serialize_snapshot(snapshot: ProjectPresaleBudgetSnapshot) -> Dict[str, Any]:
    return {
        "id": snapshot.id,
        "snapshot_no": snapshot.snapshot_no,
        "project_id": snapshot.project_id,
        "quote_id": snapshot.quote_id,
        "quote_version_id": snapshot.quote_version_id,
        "total_amount": money(snapshot.total_amount),
        "status": snapshot.status,
        "frozen_at": snapshot.frozen_at.isoformat() if snapshot.frozen_at else None,
        "frozen_by": snapshot.frozen_by,
        "source_digest": snapshot.source_digest,
        "items": [
            {
                "item_no": item.item_no,
                "cost_category": item.cost_category,
                "cost_item": item.cost_item,
                "description": item.description,
                "amount": money(item.amount),
                "source_kind": item.source_kind,
                "source_quote_id": item.source_quote_id,
            }
            for item in snapshot.items
        ],
    }


def serialize_budget(budget: ProjectBudget) -> Dict[str, Any]:
    return {
        "id": budget.id,
        "budget_no": budget.budget_no,
        "project_id": budget.project_id,
        "budget_name": budget.budget_name,
        "budget_type": budget.budget_type,
        "version": budget.version,
        "total_amount": money(budget.total_amount),
        "status": budget.status,
        "is_active": bool(budget.is_active),
        "is_initiation_baseline": bool(budget.is_initiation_baseline),
        "presale_snapshot_id": budget.presale_snapshot_id,
        "source_quote_id": budget.source_quote_id,
        "source_quote_version_id": budget.source_quote_version_id,
        "initiation_locked_at": (
            budget.initiation_locked_at.isoformat()
            if budget.initiation_locked_at
            else None
        ),
        "initiation_locked_by": budget.initiation_locked_by,
        "items": [
            {
                "id": item.id,
                "item_no": item.item_no,
                "cost_category": item.cost_category,
                "cost_item": item.cost_item,
                "description": item.description,
                "budget_amount": money(item.budget_amount),
            }
            for item in budget.items
        ],
    }
