# -*- coding: utf-8 -*-
"""项目物料持有余额操作。"""

from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.cross_project_transfer_bridge import ProjectMaterialHolding
from app.models.material import Material
from app.models.project import Project
from app.services.cross_project_transfer_bridge.errors import (
    BridgeError,
    InsufficientHoldingError,
)
from app.services.cross_project_transfer_bridge.money import as_price, as_qty


def project_location(project_id: int) -> str:
    return f"项目仓-{project_id}"


def require_tenant_project(db: Session, tenant_id: int, project_id: int) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise BridgeError("项目不存在", status_code=404)
    if project.tenant_id is not None and int(project.tenant_id) != int(tenant_id):
        raise BridgeError("项目不存在或不属于当前租户", status_code=404)
    return project


def require_material(db: Session, material_id: int) -> Material:
    material = db.query(Material).filter(Material.id == material_id).first()
    if not material:
        raise BridgeError("物料不存在", status_code=404)
    return material


def get_holding(
    db: Session,
    tenant_id: int,
    project_id: int,
    material_id: int,
    batch_number: str = "",
    location: str = "",
    for_update: bool = False,
) -> Optional[ProjectMaterialHolding]:
    batch = batch_number or ""
    loc = location or project_location(project_id)
    query = db.query(ProjectMaterialHolding).filter(
        ProjectMaterialHolding.tenant_id == tenant_id,
        ProjectMaterialHolding.project_id == project_id,
        ProjectMaterialHolding.material_id == material_id,
        ProjectMaterialHolding.batch_number == batch,
        ProjectMaterialHolding.location == loc,
    )
    if for_update:
        query = query.with_for_update()
    return query.first()


def seed_holding(
    db: Session,
    tenant_id: int,
    project_id: int,
    material_id: int,
    quantity: Decimal,
    unit_price: Decimal = Decimal("0"),
    batch_number: str = "",
    location: str = "",
    reserved_qty: Decimal = Decimal("0"),
    isolation_flag: str = "NORMAL",
) -> ProjectMaterialHolding:
    require_tenant_project(db, tenant_id, project_id)
    material = require_material(db, material_id)
    loc = location or project_location(project_id)
    batch = batch_number or ""
    holding = get_holding(
        db, tenant_id, project_id, material_id, batch, loc, for_update=True
    )
    qty = as_qty(quantity)
    price = as_price(unit_price)
    reserved = as_qty(reserved_qty)
    if holding:
        old_value = as_qty(holding.issued_qty) * as_price(holding.unit_price)
        new_value = qty * price
        holding.issued_qty = as_qty(holding.issued_qty) + qty
        holding.reserved_qty = as_qty(holding.reserved_qty) + reserved
        total = as_qty(holding.issued_qty)
        if total > 0:
            holding.unit_price = as_price((old_value + new_value) / total)
        holding.isolation_flag = isolation_flag or holding.isolation_flag
        db.flush()
        return holding

    holding = ProjectMaterialHolding(
        tenant_id=tenant_id,
        project_id=project_id,
        material_id=material_id,
        material_code=material.material_code,
        material_name=material.material_name,
        batch_number=batch,
        location=loc,
        issued_qty=qty,
        reserved_qty=reserved,
        unit_price=price,
        isolation_flag=isolation_flag or "NORMAL",
    )
    db.add(holding)
    db.flush()
    return holding


def available_qty(holding: Optional[ProjectMaterialHolding]) -> Decimal:
    if not holding:
        return as_qty(0)
    return as_qty(holding.issued_qty) + as_qty(holding.reserved_qty)


def deduct_holding(
    db: Session,
    tenant_id: int,
    project_id: int,
    material_id: int,
    quantity: Decimal,
    batch_number: str = "",
    location: str = "",
    prefer_issued: bool = True,
) -> ProjectMaterialHolding:
    holding = get_holding(
        db,
        tenant_id,
        project_id,
        material_id,
        batch_number,
        location or project_location(project_id),
        for_update=True,
    )
    need = as_qty(quantity)
    have = available_qty(holding)
    if have < need:
        raise InsufficientHoldingError(
            f"项目物料余额不足: 需要 {need}, 可用 {have}"
        )
    assert holding is not None
    remaining = need
    if prefer_issued:
        take_issued = min(as_qty(holding.issued_qty), remaining)
        holding.issued_qty = as_qty(holding.issued_qty) - take_issued
        remaining -= take_issued
        if remaining > 0:
            holding.reserved_qty = as_qty(holding.reserved_qty) - remaining
    else:
        take_reserved = min(as_qty(holding.reserved_qty), remaining)
        holding.reserved_qty = as_qty(holding.reserved_qty) - take_reserved
        remaining -= take_reserved
        if remaining > 0:
            holding.issued_qty = as_qty(holding.issued_qty) - remaining
    db.flush()
    return holding


def add_issued(
    db: Session,
    tenant_id: int,
    project_id: int,
    material: Material,
    quantity: Decimal,
    unit_price: Decimal,
    batch_number: str = "",
    location: str = "",
) -> ProjectMaterialHolding:
    return seed_holding(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        material_id=material.id,
        quantity=quantity,
        unit_price=unit_price,
        batch_number=batch_number,
        location=location or project_location(project_id),
        reserved_qty=Decimal("0"),
    )


def mark_isolation(
    holding: ProjectMaterialHolding, return_type: str
) -> None:
    if return_type == "DEFECTIVE":
        holding.isolation_flag = "DEFECTIVE"
    elif return_type == "STAGNANT":
        holding.isolation_flag = "STAGNANT"
