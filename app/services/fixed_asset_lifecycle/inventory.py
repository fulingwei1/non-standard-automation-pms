# -*- coding: utf-8 -*-
"""固定资产盘点（ZG-086 标识不清与账实差异）。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import (
    FixedAsset,
    FixedAssetInventory,
    FixedAssetInventoryLine,
)
from app.schemas.fixed_asset_lifecycle import InventoryCreate, InventoryLineCreate
from app.services.fixed_asset_lifecycle.numbers import build_no


def _next_inventory_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(FixedAssetInventory)
        .filter(FixedAssetInventory.tenant_id == tenant_id)
        .count()
    )
    return build_no("FAI", count + 1)


def _resolve_diff(line: InventoryLineCreate, asset: FixedAsset | None) -> str:
    if asset is None:
        return "SURPLUS" if line.physical_found else "DEFICIT"
    if not line.physical_found:
        return "DEFICIT"
    if line.qr_scanned and line.qr_scanned != asset.qr_code:
        return "LOCATION_MISMATCH"
    if line.physical_location and asset.location and line.physical_location != asset.location:
        return "LOCATION_MISMATCH"
    return "MATCH"


def create_inventory(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: InventoryCreate,
) -> FixedAssetInventory:
    row = FixedAssetInventory(
        tenant_id=tenant_id,
        inventory_no=_next_inventory_no(db, tenant_id),
        title=payload.title,
        inventory_date=payload.inventory_date,
        company_entity=payload.company_entity,
        status="DRAFT",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_inventory(
    db: Session, tenant_id: int | None, inventory_id: int
) -> FixedAssetInventory:
    query = db.query(FixedAssetInventory).filter(FixedAssetInventory.id == inventory_id)
    if tenant_id is not None:
        query = query.filter(FixedAssetInventory.tenant_id == tenant_id)
    row = query.first()
    if not row:
        raise ValueError("盘点单不存在或无权访问")
    return row


def add_lines(
    db: Session,
    inventory: FixedAssetInventory,
    lines: list[InventoryLineCreate],
) -> FixedAssetInventory:
    if inventory.status in ("SUBMITTED", "CLOSED"):
        raise ValueError("盘点单已提交或关闭，不可再录入")
    surplus = inventory.surplus_count
    deficit = inventory.deficit_count
    for item in lines:
        asset = None
        if item.asset_id:
            asset = (
                db.query(FixedAsset)
                .filter(
                    FixedAsset.id == item.asset_id,
                    FixedAsset.tenant_id == inventory.tenant_id,
                )
                .first()
            )
        diff = _resolve_diff(item, asset)
        if diff == "SURPLUS":
            surplus += 1
        elif diff == "DEFICIT":
            deficit += 1
        db.add(
            FixedAssetInventoryLine(
                tenant_id=inventory.tenant_id,
                inventory_id=inventory.id,
                asset_id=asset.id if asset else item.asset_id,
                asset_code=(asset.asset_code if asset else item.asset_code),
                book_status=asset.status if asset else item.book_status,
                physical_found=item.physical_found,
                physical_location=item.physical_location,
                qr_scanned=item.qr_scanned,
                diff_type=diff,
                note=item.note,
            )
        )
    inventory.surplus_count = surplus
    inventory.deficit_count = deficit
    inventory.status = "IN_PROGRESS"
    db.add(inventory)
    db.commit()
    db.refresh(inventory)
    return inventory


def submit_inventory(
    db: Session, inventory: FixedAssetInventory
) -> FixedAssetInventory:
    inventory.status = "SUBMITTED"
    db.add(inventory)
    db.commit()
    db.refresh(inventory)
    return inventory


def list_inventories(db: Session, tenant_id: int | None):
    query = db.query(FixedAssetInventory)
    if tenant_id is not None:
        query = query.filter(FixedAssetInventory.tenant_id == tenant_id)
    return query.order_by(FixedAssetInventory.id.desc())


def list_lines(db: Session, inventory_id: int):
    return (
        db.query(FixedAssetInventoryLine)
        .filter(FixedAssetInventoryLine.inventory_id == inventory_id)
        .order_by(FixedAssetInventoryLine.id.asc())
        .all()
    )
