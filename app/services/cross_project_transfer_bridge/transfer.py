# -*- coding: utf-8 -*-
"""跨项目调拨：申请、审批、原子执行。"""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.cross_project_transfer_bridge import CrossProjectTransferOrder
from app.models.project import Project, ProjectCost
from app.services.cross_project_transfer_bridge import holdings
from app.services.cross_project_transfer_bridge.audit import write_audit
from app.services.cross_project_transfer_bridge.costing import (
    reverse_source_cost,
    supplement_target_cost,
)
from app.services.cross_project_transfer_bridge.errors import BridgeError
from app.services.cross_project_transfer_bridge.impact import preview_impact
from app.services.cross_project_transfer_bridge.money import (
    as_money,
    as_price,
    as_qty,
    line_amount,
)
from app.services.cross_project_transfer_bridge.inventory_ledger import (
    write_transfer_ledger,
)
from app.utils.number_generator import generate_sequential_no


def _doc_no(db: Session) -> str:
    return generate_sequential_no(
        db=db,
        model_class=CrossProjectTransferOrder,
        no_field="transfer_no",
        prefix="CPT",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def _find_by_idem(
    db: Session, tenant_id: int, key: str
) -> Optional[CrossProjectTransferOrder]:
    return (
        db.query(CrossProjectTransferOrder)
        .filter(
            CrossProjectTransferOrder.tenant_id == tenant_id,
            CrossProjectTransferOrder.idempotency_key == key,
        )
        .first()
    )


def _enrich(order: CrossProjectTransferOrder, db: Session) -> dict:
    from_p = db.query(Project).filter(Project.id == order.from_project_id).first()
    to_p = db.query(Project).filter(Project.id == order.to_project_id).first()
    return {
        "id": order.id,
        "transfer_no": order.transfer_no,
        "idempotency_key": order.idempotency_key,
        "from_project_id": order.from_project_id,
        "to_project_id": order.to_project_id,
        "from_project_name": getattr(from_p, "project_name", None),
        "to_project_name": getattr(to_p, "project_name", None),
        "material_id": order.material_id,
        "material_code": order.material_code,
        "material_name": order.material_name,
        "batch_number": order.batch_number,
        "from_location": order.from_location,
        "to_location": order.to_location,
        "quantity": order.quantity,
        "unit_price": order.unit_price,
        "amount": order.amount,
        "transfer_reason": order.transfer_reason,
        "require_return": bool(order.require_return),
        "status": order.status,
        "impact_level": order.impact_level,
        "impact_message": order.impact_message,
        "source_cost_id": order.source_cost_id,
        "target_cost_id": order.target_cost_id,
        "out_tx_id": order.out_tx_id,
        "in_tx_id": order.in_tx_id,
        "created_by": order.created_by,
        "created_at": order.created_at,
        "executed_at": order.executed_at,
        "remark": order.remark,
    }


def _prepare_create(
    db: Session,
    tenant_id: int,
    from_project_id: int,
    to_project_id: int,
    material_id: int,
    quantity: Decimal,
    unit_price: Optional[Decimal],
    batch_number: str,
    from_location: Optional[str],
    to_location: Optional[str],
) -> dict:
    if from_project_id == to_project_id:
        raise BridgeError("源项目与目标项目不能相同")
    holdings.require_tenant_project(db, tenant_id, from_project_id)
    holdings.require_tenant_project(db, tenant_id, to_project_id)
    material = holdings.require_material(db, material_id)
    src_loc = from_location or holdings.project_location(from_project_id)
    dst_loc = to_location or holdings.project_location(to_project_id)
    batch = batch_number or ""
    risk = preview_impact(
        db, tenant_id, from_project_id, material_id, quantity, batch, src_loc
    )
    if risk["level"] == "BLOCK":
        raise BridgeError(risk["message"], status_code=409)
    holding = holdings.get_holding(
        db, tenant_id, from_project_id, material_id, batch, src_loc
    )
    price = as_price(
        unit_price if unit_price is not None else (holding.unit_price if holding else 0)
    )
    qty = as_qty(quantity)
    return {
        "material": material,
        "src_loc": src_loc,
        "dst_loc": dst_loc,
        "batch": batch,
        "risk": risk,
        "price": price,
        "qty": qty,
        "amount": line_amount(qty, price),
    }


def create_transfer(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    from_project_id: int,
    to_project_id: int,
    material_id: int,
    quantity: Decimal,
    transfer_reason: str,
    require_return: bool = False,
    unit_price: Optional[Decimal] = None,
    batch_number: str = "",
    from_location: Optional[str] = None,
    to_location: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    remark: Optional[str] = None,
) -> dict:
    key = idempotency_key or str(uuid4())
    existing = _find_by_idem(db, tenant_id, key)
    if existing:
        return _enrich(existing, db)
    prep = _prepare_create(
        db,
        tenant_id,
        from_project_id,
        to_project_id,
        material_id,
        quantity,
        unit_price,
        batch_number,
        from_location,
        to_location,
    )
    order = CrossProjectTransferOrder(
        tenant_id=tenant_id,
        transfer_no=_doc_no(db),
        idempotency_key=key,
        from_project_id=from_project_id,
        to_project_id=to_project_id,
        material_id=material_id,
        material_code=prep["material"].material_code,
        material_name=prep["material"].material_name,
        batch_number=prep["batch"],
        from_location=prep["src_loc"],
        to_location=prep["dst_loc"],
        quantity=prep["qty"],
        unit_price=prep["price"],
        amount=prep["amount"],
        transfer_reason=transfer_reason,
        require_return=bool(require_return),
        status="PENDING",
        impact_level=prep["risk"]["level"],
        impact_message=prep["risk"]["message"],
        created_by=actor_id,
        remark=remark,
    )
    db.add(order)
    db.flush()
    write_audit(
        db,
        tenant_id,
        "CREATE",
        "TRANSFER",
        order.id,
        key,
        actor_id,
        {"transfer_no": order.transfer_no, "impact": prep["risk"]},
    )
    db.commit()
    db.refresh(order)
    return _enrich(order, db)


def approve_transfer(
    db: Session,
    tenant_id: int,
    actor_id: int,
    transfer_id: int,
    approved: bool = True,
    approval_note: Optional[str] = None,
    request_id: Optional[str] = None,
) -> dict:
    order = _lock_transfer(db, tenant_id, transfer_id)
    if order.status not in {"PENDING", "DRAFT"}:
        raise BridgeError(f"当前状态不可审批: {order.status}", status_code=409)

    rid = request_id or f"approve-{order.id}-{order.status}"
    order.status = "APPROVED" if approved else "REJECTED"
    order.approver_id = actor_id
    order.approved_at = datetime.now()
    order.approval_note = approval_note
    db.flush()
    write_audit(
        db,
        tenant_id,
        "APPROVE" if approved else "REJECT",
        "TRANSFER",
        order.id,
        rid,
        actor_id,
        {"status": order.status, "note": approval_note},
    )
    db.commit()
    db.refresh(order)
    return _enrich(order, db)


def _lock_transfer(
    db: Session, tenant_id: int, transfer_id: int
) -> CrossProjectTransferOrder:
    order = (
        db.query(CrossProjectTransferOrder)
        .filter(
            CrossProjectTransferOrder.id == transfer_id,
            CrossProjectTransferOrder.tenant_id == tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not order:
        raise BridgeError("调拨单不存在", status_code=404)
    return order


def _apply_execute_books(
    db: Session, tenant_id: int, actor_id: int, order: CrossProjectTransferOrder, remark: Optional[str]
) -> dict:
    qty = as_qty(order.quantity)
    price = as_price(order.unit_price)
    amount = as_money(order.amount)
    holdings.deduct_holding(
        db,
        tenant_id,
        order.from_project_id,
        order.material_id,
        qty,
        order.batch_number,
        order.from_location,
    )
    material = holdings.require_material(db, order.material_id)
    holdings.add_issued(
        db,
        tenant_id,
        order.to_project_id,
        material,
        qty,
        price,
        order.batch_number,
        order.to_location,
    )
    moved = write_transfer_ledger(
        db,
        tenant_id,
        material_id=order.material_id,
        quantity=qty,
        unit_price=price,
        from_location=order.from_location,
        to_location=order.to_location,
        batch_number=order.batch_number,
        related_order_id=order.id,
        related_order_no=order.transfer_no,
        operator_id=actor_id,
        remark=remark or order.transfer_reason,
    )
    source_cost = reverse_source_cost(
        db, tenant_id, order.from_project_id, amount, order.id, order.transfer_no, actor_id
    )
    target_cost = supplement_target_cost(
        db, tenant_id, order.to_project_id, amount, order.id, order.transfer_no, actor_id
    )
    return {
        "amount": amount,
        "moved": moved,
        "source_cost": source_cost,
        "target_cost": target_cost,
    }


def execute_transfer(
    db: Session,
    tenant_id: int,
    actor_id: int,
    transfer_id: int,
    request_id: Optional[str] = None,
    remark: Optional[str] = None,
) -> dict:
    order = _lock_transfer(db, tenant_id, transfer_id)
    if order.status == "EXECUTED":
        return _enrich(order, db)
    if order.status != "APPROVED":
        raise BridgeError(f"仅已审批单据可执行，当前: {order.status}", status_code=409)

    rid = request_id or f"exec-{order.idempotency_key}"
    books = _apply_execute_books(db, tenant_id, actor_id, order, remark)
    order.status = "EXECUTED"
    order.executed_at = datetime.now()
    order.executed_by = actor_id
    order.source_cost_id = books["source_cost"].id
    order.target_cost_id = books["target_cost"].id
    order.out_tx_id = getattr(books["moved"]["out_transaction"], "id", None)
    order.in_tx_id = getattr(books["moved"]["in_transaction"], "id", None)
    if remark:
        order.remark = remark
    db.flush()
    write_audit(
        db,
        tenant_id,
        "EXECUTE",
        "TRANSFER",
        order.id,
        rid,
        actor_id,
        {
            "source_cost_id": books["source_cost"].id,
            "target_cost_id": books["target_cost"].id,
            "amount": str(books["amount"]),
        },
    )
    db.commit()
    db.refresh(order)
    return _enrich(order, db)


def list_cost_pairs(
    db: Session,
    tenant_id: int,
    *,
    offset: int = 0,
    limit: int = 20,
    keyword: Optional[str] = None,
) -> dict:
    query = db.query(CrossProjectTransferOrder).filter(
        CrossProjectTransferOrder.tenant_id == tenant_id,
        CrossProjectTransferOrder.status == "EXECUTED",
    )
    if keyword:
        from app.common.query_filters import apply_keyword_filter

        query = apply_keyword_filter(
            query,
            CrossProjectTransferOrder,
            keyword,
            ["transfer_no", "material_code"],
        )
    total = query.count()
    rows = (
        query.order_by(CrossProjectTransferOrder.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = []
    for order in rows:
        source_amt = None
        target_amt = None
        if order.source_cost_id:
            c = db.query(ProjectCost).filter(ProjectCost.id == order.source_cost_id).first()
            source_amt = c.amount if c else None
        if order.target_cost_id:
            c = db.query(ProjectCost).filter(ProjectCost.id == order.target_cost_id).first()
            target_amt = c.amount if c else None
        items.append(
            {
                "transfer_id": order.id,
                "transfer_no": order.transfer_no,
                "from_project_id": order.from_project_id,
                "to_project_id": order.to_project_id,
                "material_code": order.material_code,
                "quantity": order.quantity,
                "unit_price": order.unit_price,
                "amount": order.amount,
                "source_cost_id": order.source_cost_id,
                "source_cost_amount": source_amt,
                "target_cost_id": order.target_cost_id,
                "target_cost_amount": target_amt,
                "status": order.status,
            }
        )
    return {"items": items, "total": total}


def list_transfers(
    db: Session,
    tenant_id: int,
    *,
    offset: int = 0,
    limit: int = 20,
    status: Optional[str] = None,
    from_project_id: Optional[int] = None,
    to_project_id: Optional[int] = None,
    keyword: Optional[str] = None,
) -> dict:
    query = db.query(CrossProjectTransferOrder).filter(
        CrossProjectTransferOrder.tenant_id == tenant_id
    )
    if status:
        query = query.filter(CrossProjectTransferOrder.status == status)
    if from_project_id:
        query = query.filter(
            CrossProjectTransferOrder.from_project_id == from_project_id
        )
    if to_project_id:
        query = query.filter(CrossProjectTransferOrder.to_project_id == to_project_id)
    if keyword:
        from app.common.query_filters import apply_keyword_filter

        query = apply_keyword_filter(
            query,
            CrossProjectTransferOrder,
            keyword,
            ["transfer_no", "material_code"],
        )
    total = query.count()
    rows = (
        query.order_by(CrossProjectTransferOrder.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"items": [_enrich(r, db) for r in rows], "total": total}


def get_transfer(db: Session, tenant_id: int, transfer_id: int) -> dict:
    order = (
        db.query(CrossProjectTransferOrder)
        .filter(
            CrossProjectTransferOrder.id == transfer_id,
            CrossProjectTransferOrder.tenant_id == tenant_id,
        )
        .first()
    )
    if not order:
        raise BridgeError("调拨单不存在", status_code=404)
    return _enrich(order, db)
