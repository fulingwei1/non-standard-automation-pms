# -*- coding: utf-8 -*-
"""签约交接：冻结售前估算快照并生成立项分项预算草稿。"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.common.query_filters import apply_like_filter
from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.presale_budget_snapshot import (
    ProjectPresaleBudgetSnapshot,
    ProjectPresaleBudgetSnapshotItem,
)
from app.models.project import Project
from app.services.presale_budget_baseline.categories import (
    CATEGORY_LABELS,
    aggregate_presale_lines,
    money,
)


def _snapshot_no(db: Session, tenant_id: int) -> str:
    today = datetime.now().strftime("%y%m%d")
    prefix = f"PBS-{today}-"
    query = db.query(ProjectPresaleBudgetSnapshot).filter(
        ProjectPresaleBudgetSnapshot.tenant_id == tenant_id
    )
    query = apply_like_filter(
        query,
        ProjectPresaleBudgetSnapshot,
        f"{prefix}%",
        "snapshot_no",
        use_ilike=False,
    )
    latest = query.order_by(desc(ProjectPresaleBudgetSnapshot.snapshot_no)).first()
    seq = int(latest.snapshot_no.split("-")[-1]) + 1 if latest else 1
    return f"{prefix}{seq:03d}"


def _budget_no(db: Session, tenant_id: int) -> str:
    today = datetime.now().strftime("%y%m%d")
    prefix = f"BUD-{today}-"
    query = db.query(ProjectBudget)
    if tenant_id is not None:
        query = query.filter(
            (ProjectBudget.tenant_id == tenant_id) | (ProjectBudget.tenant_id.is_(None))
        )
    query = apply_like_filter(
        query, ProjectBudget, f"{prefix}%", "budget_no", use_ilike=False
    )
    latest = query.order_by(desc(ProjectBudget.budget_no)).first()
    seq = int(latest.budget_no.split("-")[-1]) + 1 if latest else 1
    return f"{prefix}{seq:03d}"


def _estimate_digest(estimate: Dict[str, Any]) -> str:
    pricing = estimate.get("pricing") or {}
    payload = {
        "cost_total": pricing.get("cost_total"),
        "items": [
            {
                "name": row.get("name"),
                "category": row.get("category"),
                "cost_total": row.get("cost_total"),
            }
            for row in (pricing.get("items") or [])
        ],
        "kinds": estimate.get("kinds") or [],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def seed_from_handover(
    db: Session,
    *,
    project: Project,
    flow: Any,
    user: Any,
) -> Dict[str, Any]:
    """
    交接建项后调用：
    1) 冻结售前估算快照（不可改金额）
    2) 生成 INITIAL 分项预算草稿（可立项调整，默认等于售前估算）
    """
    tenant_id = project.tenant_id or getattr(user, "tenant_id", None)
    if tenant_id is None:
        raise ValueError("缺少租户上下文，无法生成分项预算基线")

    existing = (
        db.query(ProjectPresaleBudgetSnapshot)
        .filter(
            ProjectPresaleBudgetSnapshot.tenant_id == tenant_id,
            ProjectPresaleBudgetSnapshot.project_id == project.id,
        )
        .first()
    )
    if existing:
        budget = (
            db.query(ProjectBudget)
            .filter(
                ProjectBudget.project_id == project.id,
                ProjectBudget.presale_snapshot_id == existing.id,
            )
            .order_by(ProjectBudget.id.desc())
            .first()
        )
        return {"snapshot": existing, "budget": budget, "created": False}

    estimate = (getattr(flow, "data", None) or {}).get("estimate") or {}
    pricing = estimate.get("pricing") or {}
    items = pricing.get("items") or []
    kinds = estimate.get("kinds") or []
    aggregated = aggregate_presale_lines(items, kinds)
    total = sum((row["amount"] for row in aggregated), Decimal("0.00"))
    if total <= 0 and pricing.get("cost_total") is not None:
        total = money(pricing.get("cost_total"))
        if total > 0 and not aggregated:
            aggregated = [
                {
                    "item_no": 1,
                    "cost_category": "OTHER",
                    "cost_item": CATEGORY_LABELS["OTHER"],
                    "description": "售前核价总额（无明细类别时兜底）",
                    "amount": total,
                    "source_kind": "service",
                }
            ]

    quote_id = getattr(flow, "quote_id", None)
    quote_version_id = getattr(flow, "quote_version_id", None)
    now = datetime.now()

    snapshot = ProjectPresaleBudgetSnapshot(
        tenant_id=tenant_id,
        snapshot_no=_snapshot_no(db, tenant_id),
        project_id=project.id,
        quote_id=quote_id,
        quote_version_id=quote_version_id,
        flow_id=getattr(flow, "id", None),
        ticket_id=getattr(flow, "ticket_id", None),
        total_amount=total,
        status="FROZEN",
        source_digest=_estimate_digest(estimate),
        frozen_by=user.id,
        frozen_at=now,
        remark="签约交接自动冻结 · 售前估算成本基线",
    )
    db.add(snapshot)
    db.flush()

    for row in aggregated:
        db.add(
            ProjectPresaleBudgetSnapshotItem(
                tenant_id=tenant_id,
                snapshot_id=snapshot.id,
                item_no=row["item_no"],
                cost_category=row["cost_category"],
                cost_item=row["cost_item"],
                description=row["description"],
                amount=row["amount"],
                source_kind=row["source_kind"],
                source_quote_id=quote_id,
                remark="售前估算快照 · 不可篡改",
            )
        )

    breakdown = {
        row["cost_category"]: float(row["amount"]) for row in aggregated
    }
    budget = ProjectBudget(
        tenant_id=tenant_id,
        budget_no=_budget_no(db, tenant_id),
        project_id=project.id,
        budget_name=f"{project.project_code} · 立项分项预算（售前交接）",
        budget_type="INITIAL",
        version="V1.0",
        total_amount=total,
        budget_breakdown=breakdown,
        status="DRAFT",
        is_active=True,
        effective_date=date.today(),
        remark="签约交接自动生成；立项前可核定调整，锁定后成为立项预算基线",
        created_by=user.id,
        presale_snapshot_id=snapshot.id,
        source_quote_id=quote_id,
        source_quote_version_id=quote_version_id,
        is_initiation_baseline=False,
    )
    db.add(budget)
    db.flush()

    for row in aggregated:
        db.add(
            ProjectBudgetItem(
                tenant_id=tenant_id,
                budget_id=budget.id,
                item_no=row["item_no"],
                cost_category=row["cost_category"],
                cost_item=row["cost_item"],
                description=row["description"],
                budget_amount=row["amount"],
                remark="源自售前估算 · 可立项调整",
            )
        )

    # 头部总额与快照对齐；后续立项锁定时再写 project.budget_amount
    if project.budget_amount is None or money(project.budget_amount) == 0:
        project.budget_amount = total

    db.flush()
    return {"snapshot": snapshot, "budget": budget, "created": True}
