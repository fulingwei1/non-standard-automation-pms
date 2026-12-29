"""呆滞料优先领用：预留锁库、跳过留痕与看板统计。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.inventory_aging_impairment import (
    InvStaleReuseReservation,
    InvStaleSkipJustification,
)
from app.models.inventory_tracking import MaterialReservation, MaterialStock
from app.services.inventory_aging_impairment.audit import write_audit
from app.services.inventory_aging_impairment.reuse_match import (
    ACTIONS,
    _available,
    _is_stale_stock,
    _qty,
    check_slow_moving_reuse_candidates,
    match_candidates,
)
from app.services.inventory_aging_impairment.rules import money

SOURCE_TYPES = ("bom", "purchase_request", "purchase_order")
SKIP_REASONS = {
    "SPEC_MISMATCH": "规格型号不符",
    "WARRANTY": "质保/有效期要求",
    "CUSTOMER_BRAND": "客户指定品牌",
    "QUALITY_RISK": "品质风险",
    "OTHER": "其他",
}

# 对外稳定导出
__all__ = [
    "ACTIONS",
    "SKIP_REASONS",
    "SOURCE_TYPES",
    "check_slow_moving_reuse_candidates",
    "match_candidates",
    "reserve_reuse",
    "reuse_dashboard",
    "serialize_reuse",
    "serialize_skip",
    "skip_justification",
]


def _lock_stock(
    db: Session,
    tenant_id: int,
    stock_id: int,
    quantity: Decimal,
    *,
    project_id: Optional[int],
    actor_id: int,
    remark: str,
) -> tuple:
    stock = (
        db.query(MaterialStock)
        .filter_by(id=stock_id, tenant_id=tenant_id)
        .with_for_update()
        .first()
    )
    if not stock:
        raise ValueError("库存记录不存在")
    avail = _available(stock)
    if quantity <= 0:
        raise ValueError("预留数量须大于 0")
    if avail < quantity:
        raise ValueError(f"可用库存不足: 需要 {quantity}, 可用 {avail}")

    stock.reserved_quantity = _qty(stock.reserved_quantity) + quantity
    stock.available_quantity = avail - quantity
    reservation_no = (
        f"SRU-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{stock.material_id}"
    )
    reservation = MaterialReservation(
        tenant_id=tenant_id,
        reservation_no=reservation_no,
        material_id=stock.material_id,
        stock_id=stock.id,
        reserved_quantity=quantity,
        used_quantity=Decimal("0"),
        remaining_quantity=quantity,
        project_id=project_id,
        reservation_date=datetime.utcnow(),
        status="ACTIVE",
        created_by=actor_id,
        remark=remark[:500] if remark else "呆滞料优先领用",
    )
    db.add(reservation)
    db.flush()
    return stock, reservation


def reserve_reuse(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    stock_id: int,
    quantity: Any,
    source_type: str,
    source_id: Optional[int] = None,
    source_ref: str = "",
    project_id: Optional[int] = None,
    note: str = "",
    request_id: Optional[str] = None,
    as_of: Optional[date] = None,
) -> InvStaleReuseReservation:
    if source_type not in SOURCE_TYPES:
        raise ValueError("source_type 须为 bom/purchase_request/purchase_order")
    req = request_id or str(uuid4())
    existing = (
        db.query(InvStaleReuseReservation)
        .filter_by(tenant_id=tenant_id, request_id=req)
        .first()
    )
    if existing:
        return existing

    as_of = as_of or date.today()
    qty = _qty(quantity)
    stock, reservation = _lock_stock(
        db,
        tenant_id,
        stock_id,
        qty,
        project_id=project_id,
        actor_id=actor_id,
        remark=note or "呆滞料优先领用",
    )
    stale_meta = _is_stale_stock(stock, as_of)
    if not stale_meta:
        raise ValueError("所选库存不是可复用呆滞料")

    unit = _qty(stock.unit_price)
    saved = money(qty * unit)
    match_type = "EXACT"
    action = "PREFER_ISSUE"
    row = InvStaleReuseReservation(
        tenant_id=tenant_id,
        reuse_no=f"REUSE-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{stock.id}",
        material_id=stock.material_id,
        material_code=stock.material_code,
        material_name=stock.material_name,
        stock_id=stock.id,
        location=stock.location or "",
        batch_number=stock.batch_number or "",
        quantity=qty,
        unit_cost=unit,
        saved_amount=saved,
        aging_days=stale_meta["aging_days"],
        aging_bucket=stale_meta["aging_bucket"],
        match_type=match_type,
        suggested_action=action,
        source_type=source_type,
        source_id=source_id,
        source_ref=(source_ref or "")[:80],
        project_id=project_id,
        inventory_reservation_id=reservation.id,
        status="ACTIVE",
        actor_id=actor_id,
        request_id=req,
        note=(note or "")[:600],
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="RESERVE_REUSE",
        target_type="reuse_reservation",
        target_id=row.id,
        detail={
            "stock_id": stock.id,
            "quantity": str(qty),
            "saved_amount": str(saved),
            "source_type": source_type,
            "source_id": source_id,
        },
        request_id=req,
    )
    return row


def skip_justification(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    material_code: str,
    reason_code: str,
    reason_note: str,
    source_type: str,
    material_id: Optional[int] = None,
    material_name: str = "",
    candidate_stock_id: Optional[int] = None,
    candidate_qty: Any = 0,
    candidate_saved_amount: Any = 0,
    source_id: Optional[int] = None,
    source_ref: str = "",
    project_id: Optional[int] = None,
    request_id: Optional[str] = None,
) -> InvStaleSkipJustification:
    if source_type not in SOURCE_TYPES:
        raise ValueError("source_type 须为 bom/purchase_request/purchase_order")
    if reason_code not in SKIP_REASONS:
        raise ValueError("请选择有效的不复用原因码")
    note = (reason_note or "").strip()
    if len(note) < 2:
        raise ValueError("不复用理由说明不能为空")
    code = (material_code or "").strip()
    if not code:
        raise ValueError("material_code 不能为空")

    req = request_id or str(uuid4())
    existing = (
        db.query(InvStaleSkipJustification)
        .filter_by(tenant_id=tenant_id, request_id=req)
        .first()
    )
    if existing:
        return existing

    row = InvStaleSkipJustification(
        tenant_id=tenant_id,
        material_id=material_id,
        material_code=code,
        material_name=(material_name or "")[:200],
        candidate_stock_id=candidate_stock_id,
        candidate_qty=_qty(candidate_qty),
        candidate_saved_amount=money(candidate_saved_amount),
        reason_code=reason_code,
        reason_note=note[:600],
        source_type=source_type,
        source_id=source_id,
        source_ref=(source_ref or "")[:80],
        project_id=project_id,
        actor_id=actor_id,
        request_id=req,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="SKIP_REUSE",
        target_type="skip_justification",
        target_id=row.id,
        detail={
            "material_code": code,
            "reason_code": reason_code,
            "reason_note": note,
            "source_type": source_type,
        },
        request_id=req,
    )
    return row


def reuse_dashboard(db: Session, tenant_id: int) -> Dict[str, Any]:
    reuses = (
        db.query(InvStaleReuseReservation)
        .filter(
            InvStaleReuseReservation.tenant_id == tenant_id,
            InvStaleReuseReservation.status.in_(["ACTIVE", "CONSUMED"]),
        )
        .all()
    )
    skips = (
        db.query(InvStaleSkipJustification)
        .filter(InvStaleSkipJustification.tenant_id == tenant_id)
        .all()
    )
    saved = money(sum((_qty(r.saved_amount) for r in reuses), Decimal("0")))
    reuse_n = len(reuses)
    skip_n = len(skips)
    total = reuse_n + skip_n
    rate = (
        (Decimal(reuse_n) / Decimal(total)).quantize(Decimal("0.0001"))
        if total
        else Decimal("0")
    )
    reason_dist: Dict[str, int] = {k: 0 for k in SKIP_REASONS}
    for s in skips:
        reason_dist[s.reason_code] = reason_dist.get(s.reason_code, 0) + 1
    return {
        "reuse_count": reuse_n,
        "skip_count": skip_n,
        "reuse_rate": str(rate),
        "reuse_rate_pct": str((rate * 100).quantize(Decimal("0.01"))),
        "total_saved_amount": str(saved),
        "skip_reason_distribution": [
            {
                "reason_code": code,
                "label": SKIP_REASONS.get(code, code),
                "count": count,
            }
            for code, count in reason_dist.items()
        ],
    }


def serialize_reuse(row: InvStaleReuseReservation) -> Dict[str, Any]:
    return {
        "id": row.id,
        "reuse_no": row.reuse_no,
        "material_id": row.material_id,
        "material_code": row.material_code,
        "material_name": row.material_name,
        "stock_id": row.stock_id,
        "location": row.location,
        "batch_number": row.batch_number,
        "quantity": str(row.quantity),
        "unit_cost": str(money(row.unit_cost)),
        "saved_amount": str(money(row.saved_amount)),
        "aging_days": row.aging_days,
        "aging_bucket": row.aging_bucket,
        "match_type": row.match_type,
        "suggested_action": row.suggested_action,
        "source_type": row.source_type,
        "source_id": row.source_id,
        "source_ref": row.source_ref,
        "project_id": row.project_id,
        "inventory_reservation_id": row.inventory_reservation_id,
        "status": row.status,
        "request_id": row.request_id,
        "note": row.note or "",
    }


def serialize_skip(row: InvStaleSkipJustification) -> Dict[str, Any]:
    return {
        "id": row.id,
        "material_id": row.material_id,
        "material_code": row.material_code,
        "material_name": row.material_name,
        "candidate_stock_id": row.candidate_stock_id,
        "candidate_qty": str(row.candidate_qty),
        "candidate_saved_amount": str(money(row.candidate_saved_amount)),
        "reason_code": row.reason_code,
        "reason_label": SKIP_REASONS.get(row.reason_code, row.reason_code),
        "reason_note": row.reason_note,
        "source_type": row.source_type,
        "source_id": row.source_id,
        "source_ref": row.source_ref,
        "project_id": row.project_id,
        "request_id": row.request_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
