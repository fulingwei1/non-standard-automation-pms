# -*- coding: utf-8 -*-
"""带欠款特批发货申请与审批。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.business_support.delivery import DeliveryOrder
from app.models.cashflow_risk import CfrSpecialShipApproval
from app.services.cashflow_risk.amounts import money
from app.services.cashflow_risk.config_service import get_or_create_config
from app.services.cashflow_risk.ship_payment_check import check_delivery_payment


def _next_request_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(CfrSpecialShipApproval)
        .filter(CfrSpecialShipApproval.tenant_id == tenant_id)
        .count()
    )
    return f"SSR{tenant_id:04d}{count + 1:05d}"


def submit_special_ship(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    delivery_order_id: int,
    justification: str,
) -> CfrSpecialShipApproval:
    cfg = get_or_create_config(db, tenant_id)
    if not cfg.enable_special_ship:
        raise ValueError("租户已关闭带欠款特批发货开关")

    delivery = (
        db.query(DeliveryOrder)
        .filter(DeliveryOrder.id == delivery_order_id)
        .first()
    )
    if not delivery:
        raise ValueError("发货单不存在")
    if delivery.tenant_id is not None and int(delivery.tenant_id) != int(tenant_id):
        raise ValueError("发货单不属于当前租户")

    check = check_delivery_payment(db, delivery, tenant_id=tenant_id)
    if money(check["arrears_amount"]) <= 0:
        raise ValueError("当前无欠款，无需特批")

    existing = (
        db.query(CfrSpecialShipApproval)
        .filter(
            CfrSpecialShipApproval.tenant_id == tenant_id,
            CfrSpecialShipApproval.delivery_order_id == delivery_order_id,
            CfrSpecialShipApproval.status == "PENDING",
        )
        .first()
    )
    if existing:
        raise ValueError("已有待审批特批申请")

    row = CfrSpecialShipApproval(
        tenant_id=tenant_id,
        delivery_order_id=delivery_order_id,
        project_id=delivery.project_id,
        customer_id=delivery.customer_id,
        request_no=_next_request_no(db, tenant_id),
        arrears_amount=money(check["arrears_amount"]),
        check_snapshot_json=json.dumps(check, ensure_ascii=False, default=str),
        justification=justification or "",
        status="PENDING",
        requester_id=actor_id,
    )
    db.add(row)
    db.flush()
    return row


def review_special_ship(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    approval_id: int,
    approve: bool,
    review_note: str = "",
) -> CfrSpecialShipApproval:
    row = (
        db.query(CfrSpecialShipApproval)
        .filter(
            CfrSpecialShipApproval.tenant_id == tenant_id,
            CfrSpecialShipApproval.id == approval_id,
        )
        .first()
    )
    if not row:
        raise ValueError("特批申请不存在")
    if row.status != "PENDING":
        raise ValueError(f"当前状态不可审批: {row.status}")

    row.status = "APPROVED" if approve else "REJECTED"
    row.reviewer_id = actor_id
    row.reviewed_at = datetime.utcnow()
    row.review_note = review_note or ""

    if approve:
        delivery = (
            db.query(DeliveryOrder)
            .filter(DeliveryOrder.id == row.delivery_order_id)
            .first()
        )
        if delivery:
            delivery.special_approval = True
            delivery.special_approver_id = actor_id
            delivery.special_approval_reason = (
                review_note or row.justification or "带欠款特批发货批准"
            )
    db.flush()
    return row


def list_special_ships(
    db: Session,
    tenant_id: int,
    *,
    status: Optional[str] = None,
    delivery_order_id: Optional[int] = None,
) -> List[CfrSpecialShipApproval]:
    q = db.query(CfrSpecialShipApproval).filter(
        CfrSpecialShipApproval.tenant_id == tenant_id
    )
    if status:
        q = q.filter(CfrSpecialShipApproval.status == status)
    if delivery_order_id is not None:
        q = q.filter(CfrSpecialShipApproval.delivery_order_id == delivery_order_id)
    return q.order_by(CfrSpecialShipApproval.id.desc()).all()


def serialize_special_ship(row: CfrSpecialShipApproval) -> Dict[str, Any]:
    try:
        snapshot = json.loads(row.check_snapshot_json or "{}")
    except Exception:
        snapshot = {}
    return {
        "id": row.id,
        "request_no": row.request_no,
        "delivery_order_id": row.delivery_order_id,
        "project_id": row.project_id,
        "customer_id": row.customer_id,
        "arrears_amount": float(money(row.arrears_amount)),
        "justification": row.justification,
        "status": row.status,
        "requester_id": row.requester_id,
        "reviewer_id": row.reviewer_id,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "review_note": row.review_note,
        "check_snapshot": snapshot,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
