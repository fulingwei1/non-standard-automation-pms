# -*- coding: utf-8 -*-
"""联动影响评估 — 呆滞料/里程碑构建（DB 查询辅助）"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.impact import EcnAffectedMaterial
from app.models.material import Material
from app.models.project.financial import ProjectMilestone
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.modules.ecn.services.linked_impact_calc import (
    ACTIVE_PO_STATUSES,
    DISPOSITION_LABELS,
    obsolete_risk_level,
    resolve_unit_price,
    suggest_disposition,
    to_decimal,
    to_float,
)


def collect_purchase_qty(
    db: Session, material_id: int, project_id: Optional[int]
) -> Dict[str, Decimal]:
    query = (
        db.query(PurchaseOrderItem)
        .join(PurchaseOrder)
        .filter(
            PurchaseOrderItem.material_id == material_id,
            PurchaseOrder.status.in_(ACTIVE_PO_STATUSES),
        )
    )
    if project_id:
        query = query.filter(PurchaseOrder.project_id == project_id)

    ordered = Decimal("0")
    received = Decimal("0")
    for item in query.all():
        ordered += to_decimal(item.quantity)
        received += to_decimal(item.received_qty)
    return {
        "ordered_qty": ordered,
        "received_qty": received,
        "in_transit_qty": max(ordered - received, Decimal("0")),
    }


def build_obsolete_items(
    db: Session,
    materials: List[EcnAffectedMaterial],
    *,
    project_id: Optional[int],
    claimable_to_customer: bool,
) -> tuple[List[Dict[str, Any]], Decimal]:
    obsolete_items: List[Dict[str, Any]] = []
    total_obsolete = Decimal("0")

    for affected in materials:
        change_type = (affected.change_type or "").upper()
        if change_type not in ("DELETE", "REMOVE", "REPLACE"):
            continue
        if not affected.material_id:
            continue

        material = db.query(Material).filter(Material.id == affected.material_id).first()
        purchase = collect_purchase_qty(db, affected.material_id, project_id)
        stock = to_decimal(getattr(material, "current_stock", 0) if material else 0)
        obsolete_qty = purchase["received_qty"] + purchase["in_transit_qty"]
        if obsolete_qty <= 0:
            obsolete_qty = stock
        if obsolete_qty <= 0:
            continue

        unit_price = resolve_unit_price(material, affected)
        obsolete_cost = (obsolete_qty * unit_price).quantize(Decimal("0.01"))
        is_standard = bool(
            getattr(material, "is_standard", False)
            or getattr(material, "is_common", False)
            or (getattr(material, "material_type", "") or "").upper()
            in ("STANDARD", "COMMON", "GENERAL")
        )
        suggestion = suggest_disposition(
            claimable_to_customer=claimable_to_customer,
            in_transit_qty=purchase["in_transit_qty"],
            ordered_qty=purchase["ordered_qty"],
            is_standard_part=is_standard,
        )
        obsolete_items.append(
            {
                "affected_material_id": affected.id,
                "material_id": affected.material_id,
                "material_code": affected.material_code
                or (material.material_code if material else None),
                "material_name": affected.material_name
                or (material.material_name if material else None),
                "change_type": change_type,
                "ordered_qty": to_float(purchase["ordered_qty"]),
                "received_qty": to_float(purchase["received_qty"]),
                "in_transit_qty": to_float(purchase["in_transit_qty"]),
                "stock_qty": to_float(stock),
                "obsolete_quantity": to_float(obsolete_qty),
                "unit_price": to_float(unit_price),
                "obsolete_cost": to_float(obsolete_cost),
                "disposition_suggestion": suggestion,
                "disposition_suggestion_label": DISPOSITION_LABELS.get(
                    suggestion, suggestion
                ),
                "is_standard_part": is_standard,
            }
        )
        total_obsolete += obsolete_cost
        affected.is_obsolete_risk = True
        affected.obsolete_quantity = obsolete_qty
        affected.obsolete_cost = obsolete_cost
        affected.obsolete_risk_level = obsolete_risk_level(obsolete_cost)
        affected.obsolete_analysis = (
            f"建议处置: {DISPOSITION_LABELS.get(suggestion, suggestion)}; "
            f"已入库{purchase['received_qty']} / 在途{purchase['in_transit_qty']} / "
            f"库存{stock}"
        )

    return obsolete_items, total_obsolete


def build_milestone_impacts(
    db: Session, project_id: Optional[int], delay_days: int
) -> tuple[List[Dict[str, Any]], bool]:
    if not project_id or delay_days <= 0:
        return [], False

    milestones = (
        db.query(ProjectMilestone)
        .filter(
            ProjectMilestone.project_id == project_id,
            ProjectMilestone.status.in_(["PENDING", "IN_PROGRESS", "PLANNED"]),
        )
        .order_by(ProjectMilestone.planned_date.asc())
        .all()
    )
    today = date.today()
    impacts: List[Dict[str, Any]] = []
    critical = False
    for ms in milestones:
        if not ms.planned_date:
            continue
        if ms.planned_date < today and ms.status != "IN_PROGRESS":
            continue
        new_date = ms.planned_date + timedelta(days=delay_days)
        is_key = bool(ms.is_key)
        if is_key:
            critical = True
        impacts.append(
            {
                "milestone_id": ms.id,
                "milestone_code": ms.milestone_code,
                "milestone_name": ms.milestone_name,
                "is_key": is_key,
                "original_date": ms.planned_date.isoformat(),
                "new_date": new_date.isoformat(),
                "delay_days": delay_days,
                "status": ms.status,
            }
        )
    return impacts, critical
