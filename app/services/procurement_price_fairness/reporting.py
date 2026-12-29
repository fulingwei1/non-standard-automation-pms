# -*- coding: utf-8 -*-
"""偏离预警、IPO CSV 导出与 RFQ 序列化。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import PpfRfq
from app.services.procurement_price_fairness import engine
from app.services.procurement_price_fairness import history as history_mod
from app.services.procurement_price_fairness.helpers import money, unit_price


def list_deviation_alerts(
    db: Session,
    *,
    rfqs: List[PpfRfq],
    threshold: Any,
    tenant_id: Optional[int],
) -> List[Dict[str, Any]]:
    ratio_threshold = engine.ratio(threshold)
    alerts: List[Dict[str, Any]] = []
    for rfq in rfqs:
        if rfq.status not in ("PENDING_PREMIUM", "AWARDED", "QUOTING"):
            continue
        hist = history_mod.get_history_for_material(
            db,
            tenant_id=tenant_id,
            material_code=rfq.material_code,
            specification=rfq.specification,
        )
        if not hist:
            continue
        probe_price = unit_price(rfq.award_unit_price or 0)
        if probe_price <= 0:
            quotes = [q for q in rfq.quotes if q.is_valid]
            if not quotes:
                continue
            probe_price = min(unit_price(q.unit_price_untaxed) for q in quotes)
        deviation = engine.calculate_deviation_ratio(
            probe_price, hist.weighted_avg_price
        )
        if deviation > ratio_threshold or (
            rfq.is_lowest_award is False
            and rfq.status in ("PENDING_PREMIUM", "AWARDED")
        ):
            alerts.append(
                {
                    "rfq_id": rfq.id,
                    "rfq_no": rfq.rfq_no,
                    "material_code": rfq.material_code,
                    "material_name": rfq.material_name,
                    "status": rfq.status,
                    "probe_unit_price": str(probe_price),
                    "historical_avg_price": str(unit_price(hist.weighted_avg_price)),
                    "historical_min_price": str(unit_price(hist.min_unit_price)),
                    "deviation_ratio": str(deviation),
                    "threshold": str(ratio_threshold),
                    "premium_reason": rfq.premium_reason,
                    "premium_approval_status": rfq.premium_approval_status,
                    "is_lowest_award": rfq.is_lowest_award,
                }
            )
    return alerts


def export_ipo_csv_rows(
    db: Session, rfqs: List[PpfRfq], tenant_id: Optional[int]
) -> Tuple[List[str], List[List[Any]]]:
    headers = [
        "rfq_no",
        "material_code",
        "material_name",
        "specification",
        "estimated_amount",
        "valid_quote_count",
        "is_single_source",
        "single_source_reason",
        "single_source_approval_status",
        "award_unit_price",
        "historical_avg_price",
        "historical_min_price",
        "deviation_ratio",
        "is_lowest_award",
        "premium_reason",
        "premium_approval_status",
        "status",
        "awarded_at",
    ]
    rows: List[List[Any]] = []
    for rfq in rfqs:
        hist = history_mod.get_history_for_material(
            db,
            tenant_id=tenant_id,
            material_code=rfq.material_code,
            specification=rfq.specification,
        )
        valid_count = engine.count_valid_quotes(list(rfq.quotes))
        rows.append(
            [
                rfq.rfq_no,
                rfq.material_code,
                rfq.material_name,
                rfq.specification or "",
                str(money(rfq.estimated_amount)),
                valid_count,
                "Y" if rfq.is_single_source else "N",
                rfq.single_source_reason or "",
                rfq.single_source_approval_status,
                str(unit_price(rfq.award_unit_price)) if rfq.award_unit_price else "",
                str(unit_price(hist.weighted_avg_price)) if hist else "",
                str(unit_price(hist.min_unit_price)) if hist else "",
                str(engine.ratio(rfq.deviation_ratio))
                if rfq.deviation_ratio is not None
                else "",
                ""
                if rfq.is_lowest_award is None
                else ("Y" if rfq.is_lowest_award else "N"),
                rfq.premium_reason or "",
                rfq.premium_approval_status,
                rfq.status,
                rfq.awarded_at.isoformat() if rfq.awarded_at else "",
            ]
        )
    return headers, rows


def serialize_rfq(rfq: PpfRfq) -> Dict[str, Any]:
    quotes = [
        {
            "id": q.id,
            "supplier_id": q.supplier_id,
            "supplier_name": q.supplier_name,
            "unit_price_untaxed": str(unit_price(q.unit_price_untaxed)),
            "unit_price_taxed": str(unit_price(q.unit_price_taxed)),
            "tax_rate": str(money(q.tax_rate)),
            "delivery_days": q.delivery_days,
            "payment_terms": q.payment_terms,
            "brand_model": q.brand_model,
            "is_valid": q.is_valid,
            "quoted_at": q.quoted_at.isoformat() if q.quoted_at else None,
        }
        for q in rfq.quotes
    ]
    return {
        "id": rfq.id,
        "tenant_id": rfq.tenant_id,
        "rfq_no": rfq.rfq_no,
        "project_id": rfq.project_id,
        "material_id": rfq.material_id,
        "material_code": rfq.material_code,
        "material_name": rfq.material_name,
        "specification": rfq.specification,
        "quantity": str(unit_price(rfq.quantity)),
        "estimated_amount": str(money(rfq.estimated_amount)),
        "status": rfq.status,
        "is_single_source": rfq.is_single_source,
        "single_source_reason": rfq.single_source_reason,
        "single_source_approval_status": rfq.single_source_approval_status,
        "awarded_quote_id": rfq.awarded_quote_id,
        "premium_reason": rfq.premium_reason,
        "premium_approval_status": rfq.premium_approval_status,
        "award_unit_price": str(unit_price(rfq.award_unit_price))
        if rfq.award_unit_price is not None
        else None,
        "award_amount": str(money(rfq.award_amount))
        if rfq.award_amount is not None
        else None,
        "deviation_ratio": str(engine.ratio(rfq.deviation_ratio))
        if rfq.deviation_ratio is not None
        else None,
        "is_lowest_award": rfq.is_lowest_award,
        "quotes": quotes,
        "valid_quote_count": engine.count_valid_quotes(quotes),
        "created_at": rfq.created_at.isoformat() if rfq.created_at else None,
        "awarded_at": rfq.awarded_at.isoformat() if rfq.awarded_at else None,
    }
