"""跌价准备计提政策读写。"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.inventory_aging_impairment import InvAgingPolicy
from app.services.inventory_aging_impairment.rules import (
    DEFAULT_RATES,
    INVENTORY_CLASSES,
    METHODS,
    default_policy_rows,
    money,
    rate_value,
)


def ensure_defaults(db: Session, tenant_id: int) -> List[InvAgingPolicy]:
    existing = (
        db.query(InvAgingPolicy)
        .filter(InvAgingPolicy.tenant_id == tenant_id)
        .all()
    )
    if existing:
        return existing
    rows = []
    for item in default_policy_rows():
        row = InvAgingPolicy(
            tenant_id=tenant_id,
            inventory_class=item["inventory_class"],
            aging_bucket=item["aging_bucket"],
            rate=item["rate"],
            method=item["method"],
            is_active=True,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def list_policies(db: Session, tenant_id: int) -> List[Dict[str, Any]]:
    rows = ensure_defaults(db, tenant_id)
    return [
        {
            "id": r.id,
            "inventory_class": r.inventory_class,
            "aging_bucket": r.aging_bucket,
            "rate": str(rate_value(r.rate)),
            "method": r.method,
            "is_active": bool(r.is_active),
            "remark": r.remark or "",
        }
        for r in sorted(
            rows, key=lambda x: (x.inventory_class, x.aging_bucket)
        )
    ]


def policy_map(db: Session, tenant_id: int) -> Dict[tuple, InvAgingPolicy]:
    rows = ensure_defaults(db, tenant_id)
    return {
        (r.inventory_class, r.aging_bucket): r
        for r in rows
        if r.is_active
    }


def upsert_policy(
    db: Session,
    tenant_id: int,
    *,
    inventory_class: str,
    aging_bucket: str,
    rate: Any,
    method: str = "MAX",
    remark: str = "",
    is_active: bool = True,
) -> InvAgingPolicy:
    if inventory_class not in INVENTORY_CLASSES:
        raise ValueError("无效的存货类别")
    if aging_bucket not in DEFAULT_RATES:
        raise ValueError("无效的库龄段")
    method = (method or "MAX").upper()
    if method not in METHODS:
        raise ValueError("无效的测算方法")
    row = (
        db.query(InvAgingPolicy)
        .filter_by(
            tenant_id=tenant_id,
            inventory_class=inventory_class,
            aging_bucket=aging_bucket,
        )
        .first()
    )
    if row is None:
        row = InvAgingPolicy(
            tenant_id=tenant_id,
            inventory_class=inventory_class,
            aging_bucket=aging_bucket,
        )
        db.add(row)
    row.rate = rate_value(rate)
    row.method = method
    row.remark = (remark or "")[:200]
    row.is_active = bool(is_active)
    db.flush()
    return row


def rate_for(
    policies: Dict[tuple, InvAgingPolicy],
    inventory_class: str,
    aging_bucket: str,
) -> tuple:
    row = policies.get((inventory_class, aging_bucket))
    if row is None:
        return rate_value(DEFAULT_RATES.get(aging_bucket, 0)), "MAX"
    return rate_value(row.rate), (row.method or "MAX").upper()


def serialize_money_fields(payload: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(payload)
    for key in ("book_cost", "provision", "net_amount", "nrv", "unit_cost"):
        if key in out and out[key] is not None:
            out[key] = str(money(out[key]))
    return out
