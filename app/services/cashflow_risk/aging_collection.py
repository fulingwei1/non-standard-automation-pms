# -*- coding: utf-8 -*-
"""超期应收账龄分级（1–30/31–60/61–90/90+）与催收跟进台账。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.cashflow_risk import CfrCollectionFollowup
from app.models.credit_aging_provision import CapCollectionRecord
from app.models.project.financial import ProjectPaymentPlan
from app.services.cashflow_risk.amounts import money

AGING_BUCKETS = (
    ("D1_30", "1–30天", 1, 30),
    ("D31_60", "31–60天", 31, 60),
    ("D61_90", "61–90天", 61, 90),
    ("D90_PLUS", "90天以上", 91, None),
)
COLLECTION_METHODS = ("CALL", "VISIT", "LETTER", "EMAIL", "LEGAL", "OTHER")


def resolve_aging_bucket(overdue_days: int) -> str:
    if overdue_days <= 0:
        return "NOT_DUE"
    for code, _label, lo, hi in AGING_BUCKETS:
        if hi is None:
            if overdue_days >= lo:
                return code
        elif lo <= overdue_days <= hi:
            return code
    return "D90_PLUS"


def _outstanding(plan: ProjectPaymentPlan) -> Decimal:
    if plan.status == "COMPLETED":
        return Decimal("0.00")
    return money(max(Decimal("0.00"), money(plan.planned_amount) - money(plan.actual_amount)))


def list_overdue_milestones(
    db: Session,
    tenant_id: int,
    *,
    as_of: Optional[date] = None,
    customer_id: Optional[int] = None,
    project_id: Optional[int] = None,
) -> Dict[str, Any]:
    """按账龄聚合超期未回款收款计划节点。"""
    as_of = as_of or date.today()
    q = db.query(ProjectPaymentPlan).filter(
        ProjectPaymentPlan.planned_date.isnot(None),
        ProjectPaymentPlan.planned_date < as_of,
        ProjectPaymentPlan.status != "COMPLETED",
        (ProjectPaymentPlan.tenant_id == tenant_id)
        | (ProjectPaymentPlan.tenant_id.is_(None)),
    )
    if project_id is not None:
        q = q.filter(ProjectPaymentPlan.project_id == project_id)

    buckets: Dict[str, Dict[str, Any]] = {
        code: {"code": code, "label": label, "count": 0, "amount": 0.0, "items": []}
        for code, label, _lo, _hi in AGING_BUCKETS
    }
    items: List[Dict[str, Any]] = []
    total_amount = Decimal("0.00")

    for plan in q.all():
        due = _outstanding(plan)
        if due <= 0:
            continue
        # customer filter via project if needed — soft skip when customer unknown
        overdue_days = (as_of - plan.planned_date).days
        if overdue_days < 1:
            continue
        bucket = resolve_aging_bucket(overdue_days)
        if bucket == "NOT_DUE":
            continue
        row = {
            "payment_plan_id": plan.id,
            "project_id": plan.project_id,
            "contract_id": plan.contract_id,
            "payment_no": plan.payment_no,
            "payment_name": plan.payment_name,
            "payment_type": plan.payment_type,
            "planned_date": plan.planned_date.isoformat(),
            "planned_amount": float(money(plan.planned_amount)),
            "actual_amount": float(money(plan.actual_amount)),
            "outstanding": float(due),
            "overdue_days": overdue_days,
            "aging_bucket": bucket,
            "status": plan.status,
            "invoice_id": plan.invoice_id,
        }
        if customer_id is not None:
            # 无直接 customer 字段时不做硬过滤；由上层 dashboard 补充
            pass
        items.append(row)
        buckets[bucket]["count"] += 1
        buckets[bucket]["amount"] = float(money(buckets[bucket]["amount"] + float(due)))
        buckets[bucket]["items"].append(row)
        total_amount = money(total_amount + due)

    return {
        "as_of": as_of.isoformat(),
        "total_count": len(items),
        "total_amount": float(total_amount),
        "aging_buckets": buckets,
        "items": items,
    }


def create_followup(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    payment_plan_id: int,
    contact_name: str,
    collection_method: str,
    result_note: str = "",
    promised_payment_date: Optional[date] = None,
    next_follow_up_date: Optional[date] = None,
    as_of: Optional[date] = None,
) -> CfrCollectionFollowup:
    if collection_method not in COLLECTION_METHODS:
        raise ValueError(f"无效催收方式: {collection_method}")

    plan = (
        db.query(ProjectPaymentPlan)
        .filter(ProjectPaymentPlan.id == payment_plan_id)
        .first()
    )
    if not plan:
        raise ValueError("收款计划不存在")
    if plan.tenant_id is not None and int(plan.tenant_id) != int(tenant_id):
        raise ValueError("收款计划不属于当前租户")

    as_of = as_of or date.today()
    overdue_days = 0
    if plan.planned_date and plan.planned_date < as_of:
        overdue_days = (as_of - plan.planned_date).days
    due = _outstanding(plan)
    bucket = resolve_aging_bucket(overdue_days)

    customer_id = _resolve_customer_id(db, plan)
    if customer_id is None:
        raise ValueError("无法解析客户，请确认收款计划关联项目/合同")

    # 同步写入既有信用催收台账，避免平行孤岛
    action = collection_method if collection_method in (
        "LETTER", "CALL", "VISIT", "LEGAL"
    ) else "OTHER"
    cap = CapCollectionRecord(
        tenant_id=tenant_id,
        customer_id=customer_id,
        invoice_id=plan.invoice_id,
        action_type=action,
        action_date=as_of,
        channel=collection_method,
        content=result_note or f"催收跟进 payment_plan#{payment_plan_id}",
        overdue_amount=due,
        follow_up_date=next_follow_up_date,
        result="PENDING",
        created_by=actor_id,
    )
    db.add(cap)
    db.flush()

    row = CfrCollectionFollowup(
        tenant_id=tenant_id,
        payment_plan_id=payment_plan_id,
        project_id=plan.project_id,
        customer_id=customer_id,
        invoice_id=plan.invoice_id,
        aging_bucket=bucket,
        overdue_days=overdue_days,
        overdue_amount=due,
        contact_name=contact_name or "",
        collection_method=collection_method,
        promised_payment_date=promised_payment_date,
        next_follow_up_date=next_follow_up_date,
        result_note=result_note or "",
        created_by=actor_id,
        cap_collection_id=cap.id,
    )
    db.add(row)
    db.flush()
    return row


def _resolve_customer_id(db: Session, plan: ProjectPaymentPlan) -> Optional[int]:
    if plan.contract_id:
        try:
            from app.models.sales.contracts import Contract

            c = db.query(Contract).filter(Contract.id == plan.contract_id).first()
            if c and getattr(c, "customer_id", None):
                return int(c.customer_id)
        except Exception:
            pass
    if plan.project_id:
        try:
            from app.models.project import Project

            p = db.query(Project).filter(Project.id == plan.project_id).first()
            if p and getattr(p, "customer_id", None):
                return int(p.customer_id)
        except Exception:
            pass
    return None


def list_followups(
    db: Session,
    tenant_id: int,
    *,
    payment_plan_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    limit: int = 100,
) -> List[CfrCollectionFollowup]:
    q = db.query(CfrCollectionFollowup).filter(
        CfrCollectionFollowup.tenant_id == tenant_id
    )
    if payment_plan_id is not None:
        q = q.filter(CfrCollectionFollowup.payment_plan_id == payment_plan_id)
    if customer_id is not None:
        q = q.filter(CfrCollectionFollowup.customer_id == customer_id)
    return (
        q.order_by(CfrCollectionFollowup.id.desc())
        .limit(max(1, min(limit, 500)))
        .all()
    )


def serialize_followup(row: CfrCollectionFollowup) -> Dict[str, Any]:
    return {
        "id": row.id,
        "payment_plan_id": row.payment_plan_id,
        "project_id": row.project_id,
        "customer_id": row.customer_id,
        "invoice_id": row.invoice_id,
        "aging_bucket": row.aging_bucket,
        "overdue_days": row.overdue_days,
        "overdue_amount": float(money(row.overdue_amount)),
        "contact_name": row.contact_name,
        "collection_method": row.collection_method,
        "promised_payment_date": (
            row.promised_payment_date.isoformat() if row.promised_payment_date else None
        ),
        "next_follow_up_date": (
            row.next_follow_up_date.isoformat() if row.next_follow_up_date else None
        ),
        "result_note": row.result_note,
        "cap_collection_id": row.cap_collection_id,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
