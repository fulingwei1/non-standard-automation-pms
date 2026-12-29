# -*- coding: utf-8 -*-
"""调拨前缺料风险预检。"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.inventory_tracking import MaterialReservation
from app.models.shortage.reports import ShortageReport
from app.services.cross_project_transfer_bridge.holdings import (
    available_qty,
    get_holding,
    project_location,
)
from app.services.cross_project_transfer_bridge.money import as_qty


def _open_shortage(
    db: Session, tenant_id: int, project_id: int, material_id: int
) -> bool:
    query = db.query(ShortageReport.id).filter(
        ShortageReport.project_id == project_id,
        ShortageReport.material_id == material_id,
    )
    if hasattr(ShortageReport, "tenant_id"):
        query = query.filter(ShortageReport.tenant_id == tenant_id)
    if hasattr(ShortageReport, "status"):
        query = query.filter(
            ShortageReport.status.in_(
                ["OPEN", "PENDING", "PROCESSING", "ACTIVE", "REPORTED"]
            )
        )
    return query.first() is not None


def _active_reservation_qty(
    db: Session, tenant_id: int, project_id: int, material_id: int
) -> Decimal:
    rows = (
        db.query(MaterialReservation)
        .filter(
            MaterialReservation.tenant_id == tenant_id,
            MaterialReservation.project_id == project_id,
            MaterialReservation.material_id == material_id,
            MaterialReservation.status.in_(["ACTIVE", "PARTIAL_USED"]),
        )
        .all()
    )
    total = Decimal("0")
    for row in rows:
        total += as_qty(row.remaining_quantity or row.reserved_quantity or 0)
    return as_qty(total)


def preview_impact(
    db: Session,
    tenant_id: int,
    from_project_id: int,
    material_id: int,
    quantity: Decimal,
    batch_number: str = "",
    from_location: str = "",
) -> dict:
    loc = from_location or project_location(from_project_id)
    holding = get_holding(
        db, tenant_id, from_project_id, material_id, batch_number, loc
    )
    available = available_qty(holding)
    reserved = as_qty(holding.reserved_qty) if holding else as_qty(0)
    need = as_qty(quantity)
    remaining = available - need
    open_shortage = _open_shortage(db, tenant_id, from_project_id, material_id)
    active_rsv = _active_reservation_qty(
        db, tenant_id, from_project_id, material_id
    )

    if remaining < 0:
        return {
            "level": "BLOCK",
            "message": f"源项目可用余额不足（可用 {available}，申请 {need}），禁止调拨",
            "available_qty": available,
            "reserved_qty": reserved,
            "remaining_after": remaining,
            "open_shortage": open_shortage,
        }

    warnings = []
    if open_shortage:
        warnings.append("源项目对该物料已有未关闭缺料上报")
    if remaining < active_rsv:
        warnings.append(
            f"调拨后剩余 {remaining} 低于活跃预留 {active_rsv}，可能引发新缺料"
        )
    if remaining < reserved:
        warnings.append("将动用源项目预留数量，可能影响后续装配齐套")

    if warnings:
        return {
            "level": "WARN",
            "message": "；".join(warnings),
            "available_qty": available,
            "reserved_qty": reserved,
            "remaining_after": remaining,
            "open_shortage": open_shortage,
        }

    return {
        "level": "NONE",
        "message": "未发现额外缺料风险",
        "available_qty": available,
        "reserved_qty": reserved,
        "remaining_after": remaining,
        "open_shortage": open_shortage,
    }
