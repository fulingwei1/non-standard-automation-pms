# -*- coding: utf-8 -*-
"""项目余料/坏料退库与成本冲回。"""

from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.cross_project_transfer_bridge import CrossProjectReturnOrder
from app.models.project import Project
from app.services.cross_project_transfer_bridge import holdings
from app.services.cross_project_transfer_bridge.audit import write_audit
from app.services.cross_project_transfer_bridge.costing import reverse_return_cost
from app.services.cross_project_transfer_bridge.inventory_ledger import (
    write_return_ledger,
)
from app.services.cross_project_transfer_bridge.money import (
    as_price,
    as_qty,
    line_amount,
)
from app.utils.number_generator import generate_sequential_no

COMMON_WAREHOUSE = "公共仓"


def _doc_no(db: Session) -> str:
    return generate_sequential_no(
        db=db,
        model_class=CrossProjectReturnOrder,
        no_field="return_no",
        prefix="CPR",
        date_format="%y%m%d",
        separator="-",
        seq_length=3,
    )


def _find_by_idem(
    db: Session, tenant_id: int, key: str
) -> Optional[CrossProjectReturnOrder]:
    return (
        db.query(CrossProjectReturnOrder)
        .filter(
            CrossProjectReturnOrder.tenant_id == tenant_id,
            CrossProjectReturnOrder.idempotency_key == key,
        )
        .first()
    )


def _enrich(order: CrossProjectReturnOrder, db: Session) -> dict:
    project = db.query(Project).filter(Project.id == order.project_id).first()
    return {
        "id": order.id,
        "return_no": order.return_no,
        "idempotency_key": order.idempotency_key,
        "project_id": order.project_id,
        "project_name": getattr(project, "project_name", None),
        "material_id": order.material_id,
        "material_code": order.material_code,
        "material_name": order.material_name,
        "batch_number": order.batch_number,
        "from_location": order.from_location,
        "to_location": order.to_location,
        "quantity": order.quantity,
        "unit_price": order.unit_price,
        "amount": order.amount,
        "return_type": order.return_type,
        "status": order.status,
        "cost_id": order.cost_id,
        "tx_id": order.tx_id,
        "created_by": order.created_by,
        "created_at": order.created_at,
        "remark": order.remark,
    }


def create_return(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    project_id: int,
    material_id: int,
    quantity: Decimal,
    return_type: str = "GOOD",
    unit_price: Optional[Decimal] = None,
    batch_number: str = "",
    from_location: Optional[str] = None,
    to_location: str = COMMON_WAREHOUSE,
    idempotency_key: Optional[str] = None,
    remark: Optional[str] = None,
) -> dict:
    key = idempotency_key or str(uuid4())
    existing = _find_by_idem(db, tenant_id, key)
    if existing:
        return _enrich(existing, db)

    holdings.require_tenant_project(db, tenant_id, project_id)
    material = holdings.require_material(db, material_id)
    src_loc = from_location or holdings.project_location(project_id)
    batch = batch_number or ""
    qty = as_qty(quantity)
    holding = holdings.deduct_holding(
        db, tenant_id, project_id, material_id, qty, batch, src_loc
    )
    price = as_price(unit_price if unit_price is not None else holding.unit_price)
    amount = line_amount(qty, price)
    rtype = (return_type or "GOOD").upper()

    order = CrossProjectReturnOrder(
        tenant_id=tenant_id,
        return_no=_doc_no(db),
        idempotency_key=key,
        project_id=project_id,
        material_id=material_id,
        material_code=material.material_code,
        material_name=material.material_name,
        batch_number=batch,
        from_location=src_loc,
        to_location=to_location or COMMON_WAREHOUSE,
        quantity=qty,
        unit_price=price,
        amount=amount,
        return_type=rtype,
        status="EXECUTED",
        created_by=actor_id,
        remark=remark,
    )
    db.add(order)
    db.flush()

    restore = rtype == "GOOD"
    if rtype in {"DEFECTIVE", "STAGNANT"}:
        holdings.mark_isolation(holding, rtype)

    ledger = write_return_ledger(
        db,
        tenant_id,
        material_id=material_id,
        quantity=qty,
        unit_price=price,
        from_location=src_loc,
        to_location=order.to_location,
        batch_number=batch,
        related_order_id=order.id,
        related_order_no=order.return_no,
        operator_id=actor_id,
        restore_stock=restore,
        remark=remark or f"{rtype} 退库",
    )
    cost = reverse_return_cost(
        db, tenant_id, project_id, amount, order.id, order.return_no, actor_id
    )
    order.cost_id = cost.id
    order.tx_id = getattr(ledger["transaction"], "id", None)
    db.flush()
    write_audit(
        db,
        tenant_id,
        "RETURN",
        "RETURN",
        order.id,
        key,
        actor_id,
        {
            "return_type": rtype,
            "cost_id": cost.id,
            "restore_stock": restore,
            "amount": str(amount),
        },
    )
    db.commit()
    db.refresh(order)
    return _enrich(order, db)


def list_returns(
    db: Session,
    tenant_id: int,
    *,
    offset: int = 0,
    limit: int = 20,
    project_id: Optional[int] = None,
    keyword: Optional[str] = None,
) -> dict:
    query = db.query(CrossProjectReturnOrder).filter(
        CrossProjectReturnOrder.tenant_id == tenant_id
    )
    if project_id:
        query = query.filter(CrossProjectReturnOrder.project_id == project_id)
    if keyword:
        from app.common.query_filters import apply_keyword_filter

        query = apply_keyword_filter(
            query,
            CrossProjectReturnOrder,
            keyword,
            ["return_no", "material_code"],
        )
    total = query.count()
    rows = (
        query.order_by(CrossProjectReturnOrder.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"items": [_enrich(r, db) for r in rows], "total": total}
