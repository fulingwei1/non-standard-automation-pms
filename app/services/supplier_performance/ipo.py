# -*- coding: utf-8 -*-
"""IPO 供应商集中度、关联方采购与单价异常核查。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.models.supplier_performance import SupplierPerfProfile, SupplierPerfWeightConfig
from app.models.vendor import Vendor
from app.services.supplier_performance.defaults import (
    DEFAULT_PRICE_ANOMALY_RATIO,
    DEFAULT_SINGLE_VENDOR_REDLINE_PCT,
    DEFAULT_TOP5_REDLINE_PCT,
    ORDER_STATUSES_FOR_SCORE,
)
from app.services.supplier_performance.engine import (
    detect_concentration_alerts,
    detect_price_anomalies,
)
from app.services.supplier_performance.helpers import money, to_float


def _vendor_amount_rows(
    db: Session, tenant_id: int, start: date, end: date
) -> List[Tuple[int, Decimal, Optional[str], Optional[str]]]:
    rows = (
        db.query(
            PurchaseOrder.supplier_id,
            func.coalesce(func.sum(PurchaseOrder.amount_with_tax), 0),
            Vendor.supplier_code,
            Vendor.supplier_name,
        )
        .outerjoin(Vendor, Vendor.id == PurchaseOrder.supplier_id)
        .filter(
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrder.status.in_(ORDER_STATUSES_FOR_SCORE + ("APPROVED",)),
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .group_by(
            PurchaseOrder.supplier_id, Vendor.supplier_code, Vendor.supplier_name
        )
        .order_by(func.coalesce(func.sum(PurchaseOrder.amount_with_tax), 0).desc())
        .all()
    )
    return [
        (int(r[0]), money(r[1]), r[2], r[3])
        for r in rows
        if r[0] is not None
    ]


def build_concentration_view(
    db: Session,
    *,
    tenant_id: int,
    start: date,
    end: date,
    weight_cfg: Optional[SupplierPerfWeightConfig],
    top_n: int = 10,
) -> Dict[str, Any]:
    vendor_rows = _vendor_amount_rows(db, tenant_id, start, end)
    amounts = [(vid, amt) for vid, amt, _, _ in vendor_rows]
    single = (
        weight_cfg.single_vendor_redline_pct
        if weight_cfg
        else DEFAULT_SINGLE_VENDOR_REDLINE_PCT
    )
    top5 = weight_cfg.top5_redline_pct if weight_cfg else DEFAULT_TOP5_REDLINE_PCT
    base = detect_concentration_alerts(
        amounts, single_redline_pct=single, top5_redline_pct=top5
    )

    profile_map = {
        p.vendor_id: p
        for p in db.query(SupplierPerfProfile)
        .filter(SupplierPerfProfile.tenant_id == tenant_id)
        .all()
    }
    name_map = {vid: (code, name) for vid, _, code, name in vendor_rows}

    enriched = []
    for row in base["rows"][: max(int(top_n), 1)]:
        vid = row["vendor_id"]
        code, name = name_map.get(vid, (None, None))
        profile = profile_map.get(vid)
        enriched.append(
            {
                **row,
                "amount": to_float(row["amount"]),
                "share_pct": to_float(row["share_pct"]),
                "vendor_code": code,
                "vendor_name": name,
                "is_related_party": bool(profile.is_related_party) if profile else False,
                "related_party_type": profile.related_party_type if profile else None,
            }
        )

    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "total_amount": to_float(base["total_amount"]),
        "top5_share_pct": to_float(base["top5_share_pct"]),
        "top5_over_redline": base["top5_over_redline"],
        "single_redline_pct": to_float(base["single_redline_pct"]),
        "top5_redline_pct": to_float(base["top5_redline_pct"]),
        "alerts": base["alerts"],
        "top_vendors": enriched,
        "vendor_count": len(vendor_rows),
    }


def related_party_purchase_summary(
    db: Session,
    *,
    tenant_id: int,
    start: date,
    end: date,
) -> Dict[str, Any]:
    profiles = (
        db.query(SupplierPerfProfile)
        .filter(
            SupplierPerfProfile.tenant_id == tenant_id,
            SupplierPerfProfile.is_related_party.is_(True),
        )
        .all()
    )
    related_ids = [p.vendor_id for p in profiles]
    if not related_ids:
        return {
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "related_party_count": 0,
            "related_party_amount": 0.0,
            "total_amount": 0.0,
            "share_pct": 0.0,
            "items": [],
        }

    total = (
        db.query(func.coalesce(func.sum(PurchaseOrder.amount_with_tax), 0))
        .filter(
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrder.status.in_(ORDER_STATUSES_FOR_SCORE + ("APPROVED",)),
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .scalar()
    )
    related_total = (
        db.query(func.coalesce(func.sum(PurchaseOrder.amount_with_tax), 0))
        .filter(
            PurchaseOrder.supplier_id.in_(related_ids),
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrder.status.in_(ORDER_STATUSES_FOR_SCORE + ("APPROVED",)),
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .scalar()
    )
    items = []
    for profile in profiles:
        vendor = db.query(Vendor).filter(Vendor.id == profile.vendor_id).first()
        amt = (
            db.query(func.coalesce(func.sum(PurchaseOrder.amount_with_tax), 0))
            .filter(
                PurchaseOrder.supplier_id == profile.vendor_id,
                PurchaseOrder.order_date >= start,
                PurchaseOrder.order_date <= end,
                PurchaseOrder.status.in_(ORDER_STATUSES_FOR_SCORE + ("APPROVED",)),
                (PurchaseOrder.tenant_id == tenant_id)
                | (PurchaseOrder.tenant_id.is_(None)),
            )
            .scalar()
        )
        items.append(
            {
                "vendor_id": profile.vendor_id,
                "vendor_code": vendor.supplier_code if vendor else None,
                "vendor_name": vendor.supplier_name if vendor else None,
                "related_party_type": profile.related_party_type,
                "related_party_note": profile.related_party_note,
                "amount": to_float(money(amt)),
            }
        )
    items.sort(key=lambda x: x["amount"] or 0, reverse=True)
    total_m = money(total)
    related_m = money(related_total)
    share = float(related_m / total_m * 100) if total_m > 0 else 0.0
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "related_party_count": len(profiles),
        "related_party_amount": to_float(related_m),
        "total_amount": to_float(total_m),
        "share_pct": round(share, 4),
        "items": items,
    }


def price_anomaly_view(
    db: Session,
    *,
    tenant_id: int,
    start: date,
    end: date,
    weight_cfg: Optional[SupplierPerfWeightConfig],
) -> Dict[str, Any]:
    rows = (
        db.query(
            PurchaseOrderItem.material_id,
            PurchaseOrderItem.material_code,
            PurchaseOrderItem.material_name,
            PurchaseOrder.supplier_id,
            Vendor.supplier_code,
            Vendor.supplier_name,
            func.avg(PurchaseOrderItem.unit_price),
        )
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
        .outerjoin(Vendor, Vendor.id == PurchaseOrder.supplier_id)
        .filter(
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrderItem.unit_price > 0,
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .group_by(
            PurchaseOrderItem.material_id,
            PurchaseOrderItem.material_code,
            PurchaseOrderItem.material_name,
            PurchaseOrder.supplier_id,
            Vendor.supplier_code,
            Vendor.supplier_name,
        )
        .all()
    )
    material_prices = [
        {
            "material_id": r[0],
            "material_code": r[1],
            "material_name": r[2],
            "vendor_id": r[3],
            "vendor_code": r[4],
            "vendor_name": r[5],
            "unit_price": money(r[6]),
        }
        for r in rows
    ]
    ratio = (
        weight_cfg.price_anomaly_ratio if weight_cfg else DEFAULT_PRICE_ANOMALY_RATIO
    )
    anomalies = detect_price_anomalies(material_prices, anomaly_ratio=ratio)
    serialized = []
    for item in anomalies:
        serialized.append(
            {
                "material_key": item["material_key"],
                "min_price": to_float(item["min_price"]),
                "max_price": to_float(item["max_price"]),
                "ratio": to_float(item["ratio"]),
                "supplier_count": item["supplier_count"],
                "items": [
                    {
                        **{k: v for k, v in sub.items() if k != "unit_price"},
                        "unit_price": to_float(sub.get("unit_price")),
                    }
                    for sub in item["items"]
                ],
            }
        )
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "anomaly_ratio": to_float(ratio),
        "count": len(serialized),
        "items": serialized,
    }


def export_ipo_csv_rows(
    concentration: Dict[str, Any],
    related: Dict[str, Any],
    anomalies: Dict[str, Any],
) -> List[List[Any]]:
    rows: List[List[Any]] = [
        ["section", "rank", "vendor_code", "vendor_name", "amount", "share_pct", "flag", "note"]
    ]
    for item in concentration.get("top_vendors") or []:
        flag = "SINGLE_REDLINE" if item.get("single_over_redline") else ""
        if item.get("is_related_party"):
            flag = (flag + "|RELATED").strip("|")
        rows.append(
            [
                "CONCENTRATION",
                item.get("rank"),
                item.get("vendor_code"),
                item.get("vendor_name"),
                item.get("amount"),
                item.get("share_pct"),
                flag,
                item.get("related_party_type") or "",
            ]
        )
    rows.append([])
    rows.append(
        [
            "RELATED_SUMMARY",
            "",
            "",
            f"关联方家数={related.get('related_party_count')}",
            related.get("related_party_amount"),
            related.get("share_pct"),
            "",
            "",
        ]
    )
    for item in related.get("items") or []:
        rows.append(
            [
                "RELATED_PARTY",
                "",
                item.get("vendor_code"),
                item.get("vendor_name"),
                item.get("amount"),
                "",
                item.get("related_party_type"),
                item.get("related_party_note") or "",
            ]
        )
    rows.append([])
    rows.append(
        ["PRICE_ANOMALY", "material", "vendor_code", "vendor_name", "unit_price", "ratio", "", ""]
    )
    for anomaly in anomalies.get("items") or []:
        for sub in anomaly.get("items") or []:
            rows.append(
                [
                    "PRICE_ANOMALY",
                    sub.get("material_code") or anomaly.get("material_key"),
                    sub.get("vendor_code"),
                    sub.get("vendor_name"),
                    sub.get("unit_price"),
                    anomaly.get("ratio"),
                    "",
                    "",
                ]
            )
    return rows
