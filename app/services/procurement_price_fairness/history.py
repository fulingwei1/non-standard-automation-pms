# -*- coding: utf-8 -*-
"""历史成交价格库汇总。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import PpfHistoryPrice, PpfRfq
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.services.procurement_price_fairness.engine import (
    unit_price,
    weighted_average_price,
)
from app.services.procurement_price_fairness.helpers import tenant_filter


COMPLETED_PO_STATUSES = (
    "APPROVED",
    "ORDERED",
    "PARTIAL_RECEIVED",
    "RECEIVED",
    "COMPLETED",
    "CLOSED",
)


def _spec_key(spec: Optional[str]) -> str:
    return (spec or "").strip()


def collect_deal_rows(
    db: Session, tenant_id: Optional[int]
) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    """从采购订单明细 + 已定标询比价汇总成交行。"""
    buckets: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}

    po_query = (
        db.query(PurchaseOrderItem, PurchaseOrder)
        .join(PurchaseOrder, PurchaseOrderItem.order_id == PurchaseOrder.id)
        .filter(PurchaseOrder.status.in_(COMPLETED_PO_STATUSES))
        .filter(PurchaseOrderItem.unit_price.isnot(None))
    )
    if tenant_id is not None:
        po_query = po_query.filter(PurchaseOrder.tenant_id == tenant_id)

    for item, order in po_query.all():
        code = (item.material_code or "").strip()
        if not code:
            continue
        key = (code, _spec_key(item.specification))
        buckets.setdefault(key, []).append(
            {
                "material_id": item.material_id,
                "material_code": code,
                "material_name": item.material_name,
                "specification": _spec_key(item.specification),
                "unit_price": unit_price(item.unit_price),
                "quantity": Decimal(str(item.quantity or 0)),
                "deal_date": order.order_date or order.approved_at or order.created_at,
            }
        )

    award_query = db.query(PpfRfq).filter(PpfRfq.status == "AWARDED")
    award_query = tenant_filter(award_query, PpfRfq, tenant_id)
    for rfq in award_query.all():
        if not rfq.award_unit_price:
            continue
        code = (rfq.material_code or "").strip()
        if not code:
            continue
        key = (code, _spec_key(rfq.specification))
        buckets.setdefault(key, []).append(
            {
                "material_id": rfq.material_id,
                "material_code": code,
                "material_name": rfq.material_name,
                "specification": _spec_key(rfq.specification),
                "unit_price": unit_price(rfq.award_unit_price),
                "quantity": Decimal(str(rfq.quantity or 0)),
                "deal_date": rfq.awarded_at,
            }
        )
    return buckets


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not hasattr(value, "hour"):
        return value
    if hasattr(value, "date"):
        try:
            return value.date()
        except Exception:
            return None
    return None


def rebuild_history_prices(
    db: Session, tenant_id: Optional[int]
) -> List[PpfHistoryPrice]:
    buckets = collect_deal_rows(db, tenant_id)
    results: List[PpfHistoryPrice] = []

    existing_q = db.query(PpfHistoryPrice)
    existing_q = tenant_filter(existing_q, PpfHistoryPrice, tenant_id)
    existing_map = {
        (r.material_code, _spec_key(r.specification)): r for r in existing_q.all()
    }

    for (code, spec), rows in buckets.items():
        prices_qtys = [(r["unit_price"], r["quantity"]) for r in rows]
        prices = [r["unit_price"] for r in rows if r["unit_price"] > 0]
        if not prices:
            continue
        dates = [d for d in (_as_date(r["deal_date"]) for r in rows) if d]
        latest_row = max(
            rows,
            key=lambda r: (_as_date(r["deal_date"]) or date.min, r["unit_price"]),
        )
        total_qty = sum((r["quantity"] for r in rows), Decimal("0"))
        row = existing_map.get((code, spec))
        if not row:
            row = PpfHistoryPrice(
                tenant_id=tenant_id,
                material_code=code,
                specification=spec,
            )
            db.add(row)
        sample = rows[0]
        row.material_id = sample.get("material_id")
        row.material_name = sample.get("material_name")
        row.min_unit_price = min(prices)
        row.weighted_avg_price = weighted_average_price(prices_qtys)
        row.latest_unit_price = unit_price(latest_row["unit_price"])
        row.deal_count = len(rows)
        row.total_quantity = total_qty
        row.last_deal_date = max(dates) if dates else None
        row.source = "PO_AND_AWARD"
        results.append(row)

    db.commit()
    for r in results:
        db.refresh(r)
    return results


def get_history_for_material(
    db: Session,
    *,
    tenant_id: Optional[int],
    material_code: str,
    specification: Optional[str] = None,
) -> Optional[PpfHistoryPrice]:
    query = db.query(PpfHistoryPrice).filter(
        PpfHistoryPrice.material_code == material_code.strip()
    )
    query = tenant_filter(query, PpfHistoryPrice, tenant_id)
    spec = _spec_key(specification)
    row = query.filter(PpfHistoryPrice.specification == spec).first()
    if row:
        return row
    # 规格未命中时回退到同物料编码最近一条
    return query.order_by(PpfHistoryPrice.updated_at.desc()).first()


def list_history_prices(
    db: Session,
    *,
    tenant_id: Optional[int],
    material_code: Optional[str] = None,
) -> List[PpfHistoryPrice]:
    query = db.query(PpfHistoryPrice)
    query = tenant_filter(query, PpfHistoryPrice, tenant_id)
    if material_code:
        query = query.filter(PpfHistoryPrice.material_code.contains(material_code.strip()))
    return query.order_by(PpfHistoryPrice.material_code.asc()).all()
