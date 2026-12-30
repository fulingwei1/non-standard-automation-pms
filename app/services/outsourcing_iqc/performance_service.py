# -*- coding: utf-8 -*-
"""外协供应商 OTD / FPY / 质量损失与评级聚合。"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.models.outsourcing import OutsourcingOrder
from app.models.outsourcing_iqc import (
    OutsourcingIqcDisposition,
    OutsourcingIqcInspection,
    OutsourcingMachiningTrack,
    OutsourcingVendorPerfScore,
)
from app.models.user import User
from app.models.vendor import Vendor
from app.services.outsourcing_iqc import constants as C
from app.services.outsourcing_iqc.query_utils import tenant_id_of
from app.services.supplier_performance.engine import assign_grade, score_from_rate


TWO = Decimal("0.01")
FOUR = Decimal("0.0001")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _pct(num: Decimal, den: Decimal) -> Decimal:
    if den <= 0:
        return Decimal("0")
    return (num / den * Decimal("100")).quantize(FOUR, rounding=ROUND_HALF_UP)


def resolve_period(
    period_type: str, period_key: str, today: Optional[date] = None
) -> Tuple[date, date]:
    """解析月/季/年窗口。"""
    today = today or date.today()
    period_type = (period_type or C.PERIOD_MONTH).upper()
    if period_type not in C.PERIOD_TYPES:
        raise HTTPException(422, f"无效期间类型: {period_type}")

    if period_type == C.PERIOD_MONTH:
        # period_key: YYYY-MM
        try:
            year_s, month_s = period_key.split("-")
            year, month = int(year_s), int(month_s)
        except (ValueError, AttributeError) as exc:
            raise HTTPException(422, "月度 period_key 须为 YYYY-MM") from exc
        return get_month_range_by_ym(year, month)

    if period_type == C.PERIOD_QUARTER:
        # period_key: YYYY-Qn
        try:
            year_s, q_s = period_key.upper().split("-Q")
            year, quarter = int(year_s), int(q_s)
            if quarter not in (1, 2, 3, 4):
                raise ValueError
        except (ValueError, AttributeError) as exc:
            raise HTTPException(422, "季度 period_key 须为 YYYY-Qn") from exc
        start_month = (quarter - 1) * 3 + 1
        start, _ = get_month_range_by_ym(year, start_month)
        _, end = get_month_range_by_ym(year, start_month + 2)
        return start, end

    # YEAR: YYYY
    try:
        year = int(period_key)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "年度 period_key 须为 YYYY") from exc
    start, _ = get_month_range_by_ym(year, 1)
    _, end = get_month_range_by_ym(year, 12)
    return start, end


def _receipt_actual_date(track: OutsourcingMachiningTrack) -> Optional[date]:
    """优先取入库节点 completed_at，避免补录日期被当成实际交期。"""
    received = track.current_stage == C.STAGE_RECEIVED or track.status == C.TRACK_CLOSED
    if not received:
        return None
    for log in track.stage_logs or []:
        if log.stage_code == C.STAGE_RECEIVED and log.completed_at:
            return log.completed_at.date()
    if track.updated_at:
        return track.updated_at.date()
    return date.today()


def compute_overall(
    *,
    otd_rate: Decimal,
    fpy_rate: Decimal,
    quality_loss_amount: Decimal,
    loss_baseline: Decimal = Decimal("10000"),
) -> Decimal:
    """OTD/FPY 加权，质量损失按基线折算扣分。"""
    loss_score = Decimal("100")
    if loss_baseline > 0 and quality_loss_amount > 0:
        ratio = (quality_loss_amount / loss_baseline).quantize(FOUR, rounding=ROUND_HALF_UP)
        loss_score = max(Decimal("0"), Decimal("100") - ratio * Decimal("100"))
        loss_score = loss_score.quantize(TWO, rounding=ROUND_HALF_UP)

    raw = (
        score_from_rate(otd_rate) * Decimal(C.OTD_WEIGHT)
        + score_from_rate(fpy_rate) * Decimal(C.FPY_WEIGHT)
        + loss_score * Decimal(C.LOSS_WEIGHT)
    ) / Decimal(C.OTD_WEIGHT + C.FPY_WEIGHT + C.LOSS_WEIGHT)
    return raw.quantize(TWO, rounding=ROUND_HALF_UP)


class PerformanceService:
    """外协供应商绩效聚合。"""

    def __init__(self, db: Session):
        self.db = db

    def _outsourcing_vendors(
        self, user: User, vendor_ids: Optional[Sequence[int]] = None
    ) -> List[Vendor]:
        tid = tenant_id_of(user)
        query = self.db.query(Vendor).filter(
            Vendor.vendor_type == "OUTSOURCING",
            Vendor.status == "ACTIVE",
        )
        if tid is not None:
            query = query.filter(or_(Vendor.tenant_id == tid, Vendor.tenant_id.is_(None)))
        if vendor_ids:
            query = query.filter(Vendor.id.in_(list(vendor_ids)))
        return query.order_by(Vendor.id.asc()).all()

    def _otd_metrics(
        self, tenant_id: Optional[int], vendor_id: int, start: date, end: date
    ) -> Dict[str, Any]:
        """按期交付：机加追踪入库日/订单实际交期 vs 承诺交期。"""
        tracks = (
            self.db.query(OutsourcingMachiningTrack)
            .filter(
                OutsourcingMachiningTrack.vendor_id == vendor_id,
                OutsourcingMachiningTrack.promised_date >= start,
                OutsourcingMachiningTrack.promised_date <= end,
            )
        )
        if tenant_id is not None:
            tracks = tracks.filter(
                or_(
                    OutsourcingMachiningTrack.tenant_id == tenant_id,
                    OutsourcingMachiningTrack.tenant_id.is_(None),
                )
            )
        on_time = 0
        late = 0
        tracked_order_ids = set()
        for track in tracks.all():
            tracked_order_ids.add(track.order_id)
            actual = _receipt_actual_date(track)
            if actual is None:
                # 未完成：若已过承诺日计延误
                if date.today() > track.promised_date:
                    late += 1
                continue
            if actual <= track.promised_date:
                on_time += 1
            else:
                late += 1

        # 未建追踪的外协单与追踪批次一并计入，避免漏计
        orders = (
            self.db.query(OutsourcingOrder)
            .filter(
                OutsourcingOrder.vendor_id == vendor_id,
                OutsourcingOrder.required_date >= start,
                OutsourcingOrder.required_date <= end,
                OutsourcingOrder.status.in_(
                    ["APPROVED", "IN_PROGRESS", "COMPLETED", "RECEIVED"]
                ),
            )
        )
        if tenant_id is not None:
            orders = orders.filter(
                or_(
                    OutsourcingOrder.tenant_id == tenant_id,
                    OutsourcingOrder.tenant_id.is_(None),
                )
            )
        if tracked_order_ids:
            orders = orders.filter(OutsourcingOrder.id.notin_(tracked_order_ids))
        for order in orders.all():
            due = order.required_date or order.estimated_date
            if not due:
                continue
            actual = order.actual_date
            if actual is None:
                if date.today() > due:
                    late += 1
                continue
            if actual <= due:
                on_time += 1
            else:
                late += 1

        total = on_time + late
        return {
            "total_batches": total,
            "on_time_batches": on_time,
            "otd_rate": _pct(Decimal(on_time), Decimal(total)),
        }

    def _fpy_metrics(
        self, tenant_id: Optional[int], vendor_id: int, start: date, end: date
    ) -> Dict[str, Any]:
        """一次检验合格率：is_first_pass 且 PASS 的送检 / 一次送检总数。"""
        query = self.db.query(OutsourcingIqcInspection).filter(
            OutsourcingIqcInspection.vendor_id == vendor_id,
            OutsourcingIqcInspection.status.in_([C.IQC_CONFIRMED, C.IQC_CLOSED]),
            OutsourcingIqcInspection.is_first_pass.is_(True),
        )
        # 按检验时间过滤；无时间则用 created_at
        query = query.filter(
            or_(
                and_(
                    OutsourcingIqcInspection.inspected_at.isnot(None),
                    OutsourcingIqcInspection.inspected_at >= datetime.combine(start, datetime.min.time()),
                    OutsourcingIqcInspection.inspected_at
                    <= datetime.combine(end, datetime.max.time()),
                ),
                and_(
                    OutsourcingIqcInspection.inspected_at.is_(None),
                    OutsourcingIqcInspection.created_at >= datetime.combine(start, datetime.min.time()),
                    OutsourcingIqcInspection.created_at
                    <= datetime.combine(end, datetime.max.time()),
                ),
            )
        )
        if tenant_id is not None:
            query = query.filter(
                or_(
                    OutsourcingIqcInspection.tenant_id == tenant_id,
                    OutsourcingIqcInspection.tenant_id.is_(None),
                )
            )
        rows = query.all()
        total = len(rows)
        first_pass = sum(1 for r in rows if r.inspect_result == C.RESULT_PASS)
        return {
            "total_inspections": total,
            "first_pass_count": first_pass,
            "fpy_rate": _pct(Decimal(first_pass), Decimal(total)),
        }

    def _quality_loss(
        self, tenant_id: Optional[int], vendor_id: int, start: date, end: date
    ) -> Decimal:
        """外协责任费用沉淀：supplier_share_amount 汇总。"""
        query = (
            self.db.query(OutsourcingIqcDisposition)
            .join(
                OutsourcingIqcInspection,
                OutsourcingIqcInspection.id == OutsourcingIqcDisposition.inspection_id,
            )
            .filter(
                OutsourcingIqcInspection.vendor_id == vendor_id,
                OutsourcingIqcDisposition.cost_party.in_(
                    [C.PARTY_SUPPLIER, C.PARTY_SHARED]
                ),
                OutsourcingIqcDisposition.created_at
                >= datetime.combine(start, datetime.min.time()),
                OutsourcingIqcDisposition.created_at
                <= datetime.combine(end, datetime.max.time()),
            )
        )
        if tenant_id is not None:
            query = query.filter(
                or_(
                    OutsourcingIqcDisposition.tenant_id == tenant_id,
                    OutsourcingIqcDisposition.tenant_id.is_(None),
                )
            )
        total = Decimal("0.00")
        for disp in query.all():
            total += Decimal(str(disp.supplier_share_amount or 0))
        return total.quantize(TWO, rounding=ROUND_HALF_UP)

    def evaluate_vendor(
        self,
        user: User,
        vendor: Vendor,
        *,
        period_type: str,
        period_key: str,
        period_start: date,
        period_end: date,
    ) -> OutsourcingVendorPerfScore:
        tid = tenant_id_of(user)
        otd = self._otd_metrics(tid, vendor.id, period_start, period_end)
        fpy = self._fpy_metrics(tid, vendor.id, period_start, period_end)
        loss = self._quality_loss(tid, vendor.id, period_start, period_end)
        overall = compute_overall(
            otd_rate=otd["otd_rate"],
            fpy_rate=fpy["fpy_rate"],
            quality_loss_amount=loss,
        )
        grade = assign_grade(
            overall,
            grade_a_min=C.GRADE_A_MIN,
            grade_b_min=C.GRADE_B_MIN,
            grade_c_min=C.GRADE_C_MIN,
        )

        existing = (
            self.db.query(OutsourcingVendorPerfScore)
            .filter(
                OutsourcingVendorPerfScore.vendor_id == vendor.id,
                OutsourcingVendorPerfScore.period_type == period_type,
                OutsourcingVendorPerfScore.period_key == period_key,
            )
        )
        if tid is not None:
            existing = existing.filter(OutsourcingVendorPerfScore.tenant_id == tid)
        row = existing.first()
        if row is None:
            row = OutsourcingVendorPerfScore(
                tenant_id=tid,
                vendor_id=vendor.id,
                period_type=period_type,
                period_key=period_key,
            )
            self.db.add(row)

        row.period_start = period_start
        row.period_end = period_end
        row.total_batches = otd["total_batches"]
        row.on_time_batches = otd["on_time_batches"]
        row.otd_rate = otd["otd_rate"]
        row.total_inspections = fpy["total_inspections"]
        row.first_pass_count = fpy["first_pass_count"]
        row.fpy_rate = fpy["fpy_rate"]
        row.quality_loss_amount = loss
        row.overall_score = overall
        row.grade = grade
        row.elimination_warn = grade == "D"
        row.calculated_at = _utcnow()
        row.calculated_by = user.id
        return row

    def evaluate_all(
        self,
        user: User,
        *,
        period_type: str,
        period_key: str,
        vendor_ids: Optional[Sequence[int]] = None,
    ) -> List[Dict[str, Any]]:
        period_type = (period_type or C.PERIOD_MONTH).upper()
        start, end = resolve_period(period_type, period_key)
        vendors = self._outsourcing_vendors(user, vendor_ids)
        results: List[OutsourcingVendorPerfScore] = []
        for vendor in vendors:
            results.append(
                self.evaluate_vendor(
                    user,
                    vendor,
                    period_type=period_type,
                    period_key=period_key,
                    period_start=start,
                    period_end=end,
                )
            )
        self.db.flush()
        ranked = sorted(
            results,
            key=lambda r: (Decimal(str(r.overall_score)), r.vendor_id),
            reverse=True,
        )
        for idx, row in enumerate(ranked, start=1):
            row.rank_no = idx
        self.db.commit()
        return [self.serialize(row, vendor_name=None) for row in ranked]

    def leaderboard(
        self,
        user: User,
        *,
        period_type: str,
        period_key: str,
    ) -> List[Dict[str, Any]]:
        tid = tenant_id_of(user)
        query = self.db.query(OutsourcingVendorPerfScore).filter(
            OutsourcingVendorPerfScore.period_type == period_type.upper(),
            OutsourcingVendorPerfScore.period_key == period_key,
        )
        if tid is not None:
            query = query.filter(OutsourcingVendorPerfScore.tenant_id == tid)
        rows = query.order_by(
            OutsourcingVendorPerfScore.rank_no.is_(None).asc(),
            OutsourcingVendorPerfScore.rank_no.asc(),
            OutsourcingVendorPerfScore.overall_score.desc(),
        ).all()
        vendor_ids = [r.vendor_id for r in rows]
        names = {}
        if vendor_ids:
            for v in self.db.query(Vendor).filter(Vendor.id.in_(vendor_ids)).all():
                names[v.id] = v.supplier_name
        return [self.serialize(r, vendor_name=names.get(r.vendor_id)) for r in rows]

    def serialize(
        self, row: OutsourcingVendorPerfScore, vendor_name: Optional[str]
    ) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "vendor_id": row.vendor_id,
            "vendor_name": vendor_name,
            "period_type": row.period_type,
            "period_key": row.period_key,
            "period_start": row.period_start.isoformat() if row.period_start else None,
            "period_end": row.period_end.isoformat() if row.period_end else None,
            "total_batches": row.total_batches,
            "on_time_batches": row.on_time_batches,
            "otd_rate": float(row.otd_rate or 0),
            "total_inspections": row.total_inspections,
            "first_pass_count": row.first_pass_count,
            "fpy_rate": float(row.fpy_rate or 0),
            "quality_loss_amount": float(row.quality_loss_amount or 0),
            "overall_score": float(row.overall_score or 0),
            "grade": row.grade,
            "rank_no": row.rank_no,
            "elimination_warn": bool(row.elimination_warn),
            "calculated_at": row.calculated_at.isoformat() if row.calculated_at else None,
        }
