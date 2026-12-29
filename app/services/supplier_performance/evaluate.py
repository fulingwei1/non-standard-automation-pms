# -*- coding: utf-8 -*-
"""期间绩效评分：OTD / IQC / 价格 / 响应汇总。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.purchase import GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem
from app.models.supplier_performance import (
    SupplierPerfPeriodScore,
    SupplierPerfProfile,
    SupplierPerfWeightConfig,
)
from app.models.vendor import Vendor
from app.services.supplier_performance.defaults import ORDER_STATUSES_FOR_SCORE
from app.services.supplier_performance.engine import (
    assign_grade,
    compute_iqc_metrics,
    compute_otd_metrics,
    compute_overall_score,
    compute_price_score,
    compute_response_score,
)
from app.services.supplier_performance.helpers import utcnow


def _weights_dict(cfg: Optional[SupplierPerfWeightConfig]) -> Dict[str, Any]:
    if cfg is None:
        return {}
    return {
        "otd_weight": cfg.otd_weight,
        "iqc_weight": cfg.iqc_weight,
        "price_weight": cfg.price_weight,
        "response_weight": cfg.response_weight,
        "grade_a_min": cfg.grade_a_min,
        "grade_b_min": cfg.grade_b_min,
        "grade_c_min": cfg.grade_c_min,
    }


def _active_vendors(
    db: Session, tenant_id: int, vendor_ids: Optional[Sequence[int]] = None
) -> List[Vendor]:
    query = db.query(Vendor).filter(
        (Vendor.tenant_id == tenant_id) | (Vendor.tenant_id.is_(None)),
        Vendor.vendor_type == "MATERIAL",
        Vendor.status == "ACTIVE",
    )
    if vendor_ids:
        query = query.filter(Vendor.id.in_(list(vendor_ids)))
    return query.order_by(Vendor.id.asc()).all()


def _orders_in_period(
    db: Session, tenant_id: int, vendor_id: int, start: date, end: date
) -> List[PurchaseOrder]:
    return (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.supplier_id == vendor_id,
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrder.status.in_(ORDER_STATUSES_FOR_SCORE),
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .all()
    )


def _first_receipt_date(db: Session, order_id: int) -> Optional[date]:
    row = (
        db.query(func.min(GoodsReceipt.receipt_date))
        .filter(GoodsReceipt.order_id == order_id)
        .scalar()
    )
    return row


def _otd_for_orders(db: Session, orders: Sequence[PurchaseOrder]) -> Dict[str, Any]:
    on_time = 0
    late = 0
    delay_sum = 0.0
    for order in orders:
        due = order.promised_date or order.required_date
        if due is None:
            continue
        received = _first_receipt_date(db, order.id)
        if received is None:
            # 尚未收货且已过交期，计延误
            if date.today() > due:
                late += 1
                delay_sum += float((date.today() - due).days)
            continue
        if received <= due:
            on_time += 1
        else:
            late += 1
            delay_sum += float((received - due).days)
    return compute_otd_metrics(
        on_time_orders=on_time, late_orders=late, delay_days_sum=delay_sum
    )


def _iqc_for_vendor(
    db: Session, tenant_id: int, vendor_id: int, start: date, end: date
) -> Dict[str, Any]:
    rows = (
        db.query(
            func.coalesce(func.sum(GoodsReceiptItem.qualified_qty), 0),
            func.coalesce(func.sum(GoodsReceiptItem.rejected_qty), 0),
        )
        .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptItem.receipt_id)
        .filter(
            GoodsReceipt.supplier_id == vendor_id,
            GoodsReceipt.receipt_date >= start,
            GoodsReceipt.receipt_date <= end,
            (GoodsReceipt.tenant_id == tenant_id) | (GoodsReceipt.tenant_id.is_(None)),
        )
        .first()
    )
    qualified = rows[0] if rows else 0
    rejected = rows[1] if rows else 0
    # 索赔/返工：不合格行次数近似
    claim_count = (
        db.query(func.count(GoodsReceiptItem.id))
        .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptItem.receipt_id)
        .filter(
            GoodsReceipt.supplier_id == vendor_id,
            GoodsReceipt.receipt_date >= start,
            GoodsReceipt.receipt_date <= end,
            GoodsReceiptItem.rejected_qty > 0,
            (GoodsReceipt.tenant_id == tenant_id) | (GoodsReceipt.tenant_id.is_(None)),
        )
        .scalar()
        or 0
    )
    return compute_iqc_metrics(
        qualified_qty=qualified,
        rejected_qty=rejected,
        claim_count=int(claim_count),
        rework_count=int(claim_count),
    )


def _price_and_response(
    db: Session, tenant_id: int, vendor_id: int, orders: Sequence[PurchaseOrder], start: date, end: date
) -> Dict[str, Decimal]:
    supplier_avg = (
        db.query(func.avg(PurchaseOrderItem.unit_price))
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
        .filter(
            PurchaseOrder.supplier_id == vendor_id,
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrderItem.unit_price > 0,
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .scalar()
    )
    market_avg = (
        db.query(func.avg(PurchaseOrderItem.unit_price))
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
        .filter(
            PurchaseOrder.order_date >= start,
            PurchaseOrder.order_date <= end,
            PurchaseOrderItem.unit_price > 0,
            (PurchaseOrder.tenant_id == tenant_id) | (PurchaseOrder.tenant_id.is_(None)),
        )
        .scalar()
    )
    price_score = compute_price_score(
        supplier_avg_unit_price=supplier_avg, market_avg_unit_price=market_avg
    )

    hours: List[float] = []
    for order in orders:
        if order.submitted_at and order.approved_at:
            delta = (order.approved_at - order.submitted_at).total_seconds() / 3600.0
            if delta >= 0:
                hours.append(delta)
    avg_hours = sum(hours) / len(hours) if hours else 0
    response_score = compute_response_score(avg_response_hours=avg_hours)
    return {"price_score": price_score, "response_score": response_score}


def evaluate_vendor_period(
    db: Session,
    *,
    tenant_id: int,
    vendor: Vendor,
    period_type: str,
    period_key: str,
    period_start: date,
    period_end: date,
    weight_cfg: Optional[SupplierPerfWeightConfig],
    calculated_by: Optional[int],
) -> Optional[SupplierPerfPeriodScore]:
    orders = _orders_in_period(db, tenant_id, vendor.id, period_start, period_end)
    otd = _otd_for_orders(db, orders)
    iqc = _iqc_for_vendor(db, tenant_id, vendor.id, period_start, period_end)
    price_resp = _price_and_response(
        db, tenant_id, vendor.id, orders, period_start, period_end
    )
    weights = _weights_dict(weight_cfg)
    overall = compute_overall_score(
        otd_rate=otd["otd_rate"],
        iqc_pass_rate=iqc["iqc_pass_rate"],
        price_score=price_resp["price_score"],
        response_score=price_resp["response_score"],
        claim_count=iqc["claim_count"],
        rework_count=iqc["rework_count"],
        **{k: v for k, v in weights.items() if k.endswith("_weight")},
    )
    grade = assign_grade(
        overall,
        grade_a_min=weights.get("grade_a_min"),
        grade_b_min=weights.get("grade_b_min"),
        grade_c_min=weights.get("grade_c_min"),
    )

    existing = (
        db.query(SupplierPerfPeriodScore)
        .filter(
            SupplierPerfPeriodScore.tenant_id == tenant_id,
            SupplierPerfPeriodScore.vendor_id == vendor.id,
            SupplierPerfPeriodScore.period_type == period_type,
            SupplierPerfPeriodScore.period_key == period_key,
        )
        .first()
    )
    row = existing or SupplierPerfPeriodScore(
        tenant_id=tenant_id,
        vendor_id=vendor.id,
        period_type=period_type,
        period_key=period_key,
    )
    row.period_start = period_start
    row.period_end = period_end
    row.total_orders = otd["total_orders"]
    row.on_time_orders = otd["on_time_orders"]
    row.late_orders = otd["late_orders"]
    row.otd_rate = otd["otd_rate"]
    row.avg_delay_days = otd["avg_delay_days"]
    row.qualified_qty = iqc["qualified_qty"]
    row.rejected_qty = iqc["rejected_qty"]
    row.iqc_pass_rate = iqc["iqc_pass_rate"]
    row.claim_count = iqc["claim_count"]
    row.rework_count = iqc["rework_count"]
    row.price_score = price_resp["price_score"]
    row.response_score = price_resp["response_score"]
    row.overall_score = overall
    row.grade = grade
    row.status = "CALCULATED"
    row.calculated_at = utcnow()
    row.calculated_by = calculated_by
    if existing is None:
        db.add(row)
    return row


def evaluate_all(
    db: Session,
    *,
    tenant_id: int,
    period_type: str,
    period_key: str,
    period_start: date,
    period_end: date,
    weight_cfg: Optional[SupplierPerfWeightConfig],
    calculated_by: Optional[int],
    vendor_ids: Optional[Sequence[int]] = None,
) -> List[SupplierPerfPeriodScore]:
    vendors = _active_vendors(db, tenant_id, vendor_ids)
    results: List[SupplierPerfPeriodScore] = []
    for vendor in vendors:
        # 冻结/黑名单仍可评分，但前端可过滤
        profile = (
            db.query(SupplierPerfProfile)
            .filter(
                SupplierPerfProfile.tenant_id == tenant_id,
                SupplierPerfProfile.vendor_id == vendor.id,
            )
            .first()
        )
        if profile and profile.cooperation_status == "BLACKLISTED":
            continue
        score = evaluate_vendor_period(
            db,
            tenant_id=tenant_id,
            vendor=vendor,
            period_type=period_type,
            period_key=period_key,
            period_start=period_start,
            period_end=period_end,
            weight_cfg=weight_cfg,
            calculated_by=calculated_by,
        )
        if score is not None:
            results.append(score)
    db.flush()
    ranked = sorted(
        results, key=lambda r: (Decimal(str(r.overall_score)), r.vendor_id), reverse=True
    )
    for idx, row in enumerate(ranked, start=1):
        row.rank_no = idx
    db.commit()
    for row in ranked:
        db.refresh(row)
    return ranked
