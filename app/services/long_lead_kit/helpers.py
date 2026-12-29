# -*- coding: utf-8 -*-
"""长交期齐套服务共用辅助方法。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.assembly_kit import BomItemAssemblyAttrs
from app.models.long_lead_kit import LongLeadMaterialMark
from app.models.material import BomHeader, BomItem, Material
from app.models.project import Project
from app.models.project.lifecycle import ProjectStage
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.models.user import User
from app.services.purchase.in_transit import (
    PURCHASE_IN_TRANSIT_ORDER_STATUSES,
    get_purchase_in_transit_qty,
)


def tenant_filter(query, model, tenant_id: Optional[int]):
    if tenant_id is not None and hasattr(model, "tenant_id"):
        return query.filter(model.tenant_id == tenant_id)
    return query


def to_decimal(value: Any) -> Decimal:
    try:
        return Decimal(value or 0)
    except Exception:
        return Decimal("0")


def get_project(db: Session, project_id: int, tenant_id: Optional[int] = None) -> Project:
    query = db.query(Project).filter(Project.id == project_id)
    query = tenant_filter(query, Project, tenant_id)
    project = query.first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


def get_assembly_required_date(
    db: Session, project_id: int, stage_code: str = "S5"
) -> Optional[date]:
    stage = (
        db.query(ProjectStage)
        .filter(
            ProjectStage.project_id == project_id,
            ProjectStage.stage_code == stage_code,
        )
        .first()
    )
    if stage and stage.planned_start_date:
        return stage.planned_start_date
    project = db.query(Project).filter(Project.id == project_id).first()
    if project and getattr(project, "planned_end_date", None):
        return project.planned_end_date
    return None


def list_project_bom_items(db: Session, project_id: int) -> List[BomItem]:
    headers = (
        db.query(BomHeader)
        .filter(BomHeader.project_id == project_id, BomHeader.is_latest.is_(True))
        .all()
    )
    items: List[BomItem] = []
    for header in headers:
        items.extend(list(header.items.all()))
    return items


def get_marks_map(
    db: Session, material_ids: List[int], tenant_id: Optional[int]
) -> Dict[int, LongLeadMaterialMark]:
    if not material_ids:
        return {}
    query = db.query(LongLeadMaterialMark).filter(
        LongLeadMaterialMark.material_id.in_(material_ids)
    )
    query = tenant_filter(query, LongLeadMaterialMark, tenant_id)
    return {m.material_id: m for m in query.all()}


def get_assembly_attrs_map(
    db: Session, bom_item_ids: List[int]
) -> Dict[int, BomItemAssemblyAttrs]:
    """BOM 行 → 装配属性（工站/阶段）。"""
    if not bom_item_ids:
        return {}
    rows = (
        db.query(BomItemAssemblyAttrs)
        .filter(BomItemAssemblyAttrs.bom_item_id.in_(bom_item_ids))
        .all()
    )
    return {r.bom_item_id: r for r in rows}


def get_available_qty(
    db: Session, material: Optional[Material], material_id: Optional[int]
) -> Decimal:
    if material_id:
        try:
            from sqlalchemy import func
            from app.models.inventory_tracking import MaterialStock

            stock_count, available_qty = (
                db.query(
                    func.count(MaterialStock.id),
                    func.coalesce(func.sum(MaterialStock.available_quantity), 0),
                )
                .filter(MaterialStock.material_id == material_id)
                .one()
            )
            if stock_count and Decimal(stock_count) > 0:
                return Decimal(available_qty or 0)
        except Exception:
            pass
    if material is not None:
        return Decimal(material.current_stock or 0)
    return Decimal("0")


def _buyer_name(db: Session, user_id: Optional[int]) -> Optional[str]:
    if not user_id:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None
    return (
        getattr(user, "display_name", None)
        or getattr(user, "real_name", None)
        or getattr(user, "username", None)
    )


def _supplier_name(order: PurchaseOrder) -> Optional[str]:
    vendor = getattr(order, "vendor", None)
    if vendor is None:
        return None
    return getattr(vendor, "vendor_name", None) or getattr(vendor, "name", None)


def empty_po_context(in_transit: Decimal = Decimal("0")) -> Dict[str, Any]:
    return {
        "has_purchase_order": False,
        "eta": None,
        "promised_date": None,
        "purchase_order_id": None,
        "purchase_order_no": None,
        "buyer_id": None,
        "buyer_name": None,
        "supplier_id": None,
        "supplier_name": None,
        "in_transit_qty": in_transit,
    }


def get_open_po_context(
    db: Session, material_id: Optional[int], project_id: Optional[int] = None
) -> Dict[str, Any]:
    if not material_id:
        return empty_po_context()

    statuses = PURCHASE_IN_TRANSIT_ORDER_STATUSES + ("DRAFT", "SUBMITTED", "PENDING")
    query = (
        db.query(PurchaseOrderItem, PurchaseOrder)
        .join(PurchaseOrder, PurchaseOrderItem.order_id == PurchaseOrder.id)
        .filter(PurchaseOrderItem.material_id == material_id)
        .filter(PurchaseOrder.status.in_(statuses))
    )
    if project_id:
        query = query.filter(
            (PurchaseOrder.project_id == project_id) | (PurchaseOrder.project_id.is_(None))
        )
    rows = query.order_by(PurchaseOrderItem.id.desc()).all()
    in_transit = get_purchase_in_transit_qty(db, material_id)
    if not rows:
        return empty_po_context(in_transit)

    item, order = rows[0]
    eta = item.promised_date or order.promised_date or item.required_date
    return {
        "has_purchase_order": True,
        "eta": eta,
        "promised_date": item.promised_date or order.promised_date,
        "purchase_order_id": order.id,
        "purchase_order_no": order.order_no,
        "buyer_id": order.created_by,
        "buyer_name": _buyer_name(db, order.created_by),
        "supplier_id": order.supplier_id,
        "supplier_name": _supplier_name(order),
        "in_transit_qty": in_transit,
    }
