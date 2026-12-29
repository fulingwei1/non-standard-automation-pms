# -*- coding: utf-8 -*-
"""库存调拨/退库流水写入（已领物料可不依赖仓位可用量）。"""

from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.inventory_tracking import MaterialStock
from app.services.cross_project_transfer_bridge.money import as_price, as_qty
from app.services.inventory.stock_update_service import (
    InsufficientStockError,
    StockUpdateService,
)
from app.services.inventory.transaction_service import TransactionService


def write_transfer_ledger(
    db: Session,
    tenant_id: int,
    *,
    material_id: int,
    quantity: Decimal,
    unit_price: Decimal,
    from_location: str,
    to_location: str,
    batch_number: str = "",
    related_order_id: Optional[int] = None,
    related_order_no: Optional[str] = None,
    operator_id: Optional[int] = None,
    remark: Optional[str] = None,
) -> dict:
    tx = TransactionService(db, tenant_id)
    stock = StockUpdateService(db, tenant_id)
    qty = as_qty(quantity)
    price = as_price(unit_price)
    batch = batch_number or None

    out_tx = tx.create_transaction(
        material_id=material_id,
        transaction_type="ISSUE",
        quantity=qty,
        unit_price=price,
        source_location=from_location,
        batch_number=batch,
        related_order_id=related_order_id,
        related_order_type="CROSS_PROJECT_TRANSFER",
        related_order_no=related_order_no,
        operator_id=operator_id,
        remark=f"跨项目调出至 {to_location} - {remark or ''}",
    )
    in_tx = tx.create_transaction(
        material_id=material_id,
        transaction_type="TRANSFER_IN",
        quantity=qty,
        unit_price=price,
        source_location=from_location,
        target_location=to_location,
        batch_number=batch,
        related_order_id=related_order_id,
        related_order_type="CROSS_PROJECT_TRANSFER",
        related_order_no=related_order_no,
        operator_id=operator_id,
        remark=f"跨项目调入自 {from_location} - {remark or ''}",
    )

    source = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tenant_id,
            MaterialStock.material_id == material_id,
            MaterialStock.location == from_location,
            MaterialStock.batch_number == (batch_number or ""),
        )
        .first()
    )
    if source and as_qty(source.available_quantity) >= qty:
        stock.update_stock(
            material_id=material_id,
            quantity=qty,
            transaction_type="ISSUE",
            location=from_location,
            batch_number=batch_number or "",
        )
        stock.update_stock(
            material_id=material_id,
            quantity=qty,
            transaction_type="TRANSFER_IN",
            location=to_location,
            batch_number=batch_number or "",
            unit_price=price,
        )
    return {"out_transaction": out_tx, "in_transaction": in_tx}


def write_return_ledger(
    db: Session,
    tenant_id: int,
    *,
    material_id: int,
    quantity: Decimal,
    unit_price: Decimal,
    from_location: str,
    to_location: str,
    batch_number: str = "",
    related_order_id: Optional[int] = None,
    related_order_no: Optional[str] = None,
    operator_id: Optional[int] = None,
    restore_stock: bool = True,
    remark: Optional[str] = None,
) -> dict:
    tx = TransactionService(db, tenant_id)
    stock_svc = StockUpdateService(db, tenant_id)
    qty = as_qty(quantity)
    price = as_price(unit_price)
    batch = batch_number or f"CPT-RET-{related_order_no or 'X'}"

    transaction = tx.create_transaction(
        material_id=material_id,
        transaction_type="RETURN",
        quantity=qty,
        unit_price=price,
        source_location=from_location,
        target_location=to_location,
        batch_number=batch,
        related_order_id=related_order_id,
        related_order_type="CROSS_PROJECT_RETURN",
        related_order_no=related_order_no,
        operator_id=operator_id,
        remark=remark,
    )
    stock = None
    if restore_stock:
        try:
            stock = stock_svc.update_stock(
                material_id=material_id,
                quantity=qty,
                transaction_type="RETURN",
                location=to_location,
                batch_number=batch,
                unit_price=price,
            )
        except InsufficientStockError:
            stock = None
    return {"transaction": transaction, "stock": stock}
