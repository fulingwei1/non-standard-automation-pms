# -*- coding: utf-8 -*-
"""供应商交期质量绩效与 IPO 核查服务门面。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.supplier_performance import (
    SupplierPerfPeriodScore,
    SupplierPerfProfile,
)
from app.models.user import User
from app.models.vendor import Vendor
from app.services.supplier_performance.defaults import (
    ADMISSION_STATUSES,
    COOPERATION_STATUSES,
    DEFAULT_CERT_WARN_DAYS,
    RELATED_PARTY_TYPES,
)
from app.services.supplier_performance.engine import (
    build_leaderboard_buckets,
    cert_expiry_status,
)
from app.services.supplier_performance.evaluate import evaluate_all
from app.services.supplier_performance.helpers import (
    get_vendor_or_404,
    parse_period,
    require_tenant_id,
    to_float,
    utcnow,
)
from app.services.supplier_performance.ipo import (
    build_concentration_view,
    export_ipo_csv_rows,
    price_anomaly_view,
    related_party_purchase_summary,
)
from app.services.supplier_performance.weights import (
    get_weight_config as load_weight_config,
    get_weight_row,
    upsert_weight_config as save_weight_config,
)


class SupplierPerformanceService:
    """准入资质、绩效评分、IPO 核查。"""

    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        self.tenant_id = require_tenant_id(user)

    def get_weight_config(self) -> Dict[str, Any]:
        return load_weight_config(self.db, self.tenant_id)

    def upsert_weight_config(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return save_weight_config(self.db, self.user, self.tenant_id, payload)

    def _get_weight_row(self):
        return get_weight_row(self.db, self.tenant_id)

    # ------------------------------------------------------------------
    # 准入 / 资质 / 关联方
    # ------------------------------------------------------------------
    def list_profiles(
        self,
        *,
        cooperation_status: Optional[str] = None,
        related_only: bool = False,
        keyword: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        warn_days = self._cert_warn_days()
        vendors = (
            self.db.query(Vendor)
            .filter(
                (Vendor.tenant_id == self.tenant_id) | (Vendor.tenant_id.is_(None)),
                Vendor.vendor_type == "MATERIAL",
            )
            .order_by(Vendor.supplier_code.asc())
            .all()
        )
        profiles = {
            p.vendor_id: p
            for p in self.db.query(SupplierPerfProfile)
            .filter(SupplierPerfProfile.tenant_id == self.tenant_id)
            .all()
        }
        result = []
        for vendor in vendors:
            if keyword:
                text = f"{vendor.supplier_code} {vendor.supplier_name}".lower()
                if keyword.lower() not in text:
                    continue
            profile = profiles.get(vendor.id)
            payload = self._profile_payload(vendor, profile, warn_days)
            if cooperation_status and payload["cooperation_status"] != cooperation_status:
                continue
            if related_only and not payload["is_related_party"]:
                continue
            result.append(payload)
        return result

    def upsert_profile(self, vendor_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        vendor = get_vendor_or_404(self.db, vendor_id, self.tenant_id)
        self._validate_profile_payload(payload)
        row = (
            self.db.query(SupplierPerfProfile)
            .filter(
                SupplierPerfProfile.tenant_id == self.tenant_id,
                SupplierPerfProfile.vendor_id == vendor_id,
            )
            .first()
        )
        if row is None:
            row = SupplierPerfProfile(
                tenant_id=self.tenant_id,
                vendor_id=vendor_id,
                created_by=self.user.id,
            )
            self.db.add(row)

        for key, value in payload.items():
            if value is not None and hasattr(row, key):
                setattr(row, key, value)
        if payload.get("admission_status") == "APPROVED" and row.approved_at is None:
            row.approved_by = self.user.id
            row.approved_at = utcnow()
        self.db.commit()
        self.db.refresh(row)
        return self._profile_payload(vendor, row, self._cert_warn_days())

    def approve_admission(self, vendor_id: int, note: Optional[str] = None) -> Dict[str, Any]:
        return self.upsert_profile(
            vendor_id,
            {
                "admission_status": "APPROVED",
                "cooperation_status": "ACTIVE",
                "remark": note,
            },
        )

    def set_cooperation_status(
        self, vendor_id: int, status: str, note: Optional[str] = None
    ) -> Dict[str, Any]:
        if status not in COOPERATION_STATUSES:
            raise HTTPException(400, "无效合作状态")
        return self.upsert_profile(
            vendor_id, {"cooperation_status": status, "remark": note}
        )

    def qualification_alerts(self) -> Dict[str, Any]:
        warn_days = self._cert_warn_days()
        profiles = self.list_profiles()
        alerts = []
        for item in profiles:
            for field, status_key in (
                ("business_license_expiry", "license_status"),
                ("iso_cert_expiry", "iso_status"),
                ("industry_cert_expiry", "industry_cert_status"),
            ):
                status = item.get(status_key)
                if status in ("WARN", "EXPIRED"):
                    alerts.append(
                        {
                            "vendor_id": item["vendor_id"],
                            "vendor_code": item["vendor_code"],
                            "vendor_name": item["vendor_name"],
                            "field": field,
                            "expiry": item.get(field),
                            "status": status,
                            "cooperation_status": item["cooperation_status"],
                        }
                    )
            next_review = item.get("next_annual_review_date")
            if next_review:
                status = cert_expiry_status(
                    date.fromisoformat(str(next_review)[:10])
                    if not isinstance(next_review, date)
                    else next_review,
                    warn_days=warn_days,
                )
                if status in ("WARN", "EXPIRED"):
                    alerts.append(
                        {
                            "vendor_id": item["vendor_id"],
                            "vendor_code": item["vendor_code"],
                            "vendor_name": item["vendor_name"],
                            "field": "next_annual_review_date",
                            "expiry": next_review,
                            "status": status,
                            "cooperation_status": item["cooperation_status"],
                        }
                    )
        return {"warn_days": warn_days, "count": len(alerts), "items": alerts}

    def _cert_warn_days(self) -> int:
        cfg = self._get_weight_row()
        return int(cfg.cert_warn_days) if cfg else DEFAULT_CERT_WARN_DAYS

    def _validate_profile_payload(self, payload: Dict[str, Any]) -> None:
        admission = payload.get("admission_status")
        if admission is not None and admission not in ADMISSION_STATUSES:
            raise HTTPException(400, "无效准入状态")
        coop = payload.get("cooperation_status")
        if coop is not None and coop not in COOPERATION_STATUSES:
            raise HTTPException(400, "无效合作状态")
        related_type = payload.get("related_party_type")
        if related_type is not None and related_type not in RELATED_PARTY_TYPES:
            raise HTTPException(400, "无效关联方类型")

    def _profile_payload(
        self,
        vendor: Vendor,
        profile: Optional[SupplierPerfProfile],
        warn_days: int,
    ) -> Dict[str, Any]:
        today = date.today()
        if profile is None:
            return {
                "id": None,
                "tenant_id": self.tenant_id,
                "vendor_id": vendor.id,
                "vendor_code": vendor.supplier_code,
                "vendor_name": vendor.supplier_name,
                "admission_status": "PENDING",
                "cooperation_status": "ACTIVE",
                "is_related_party": False,
                "related_party_type": None,
                "related_party_note": None,
                "business_license_expiry": None,
                "iso_cert_expiry": None,
                "industry_cert_expiry": None,
                "qualification_remark": None,
                "last_annual_review_date": None,
                "next_annual_review_date": None,
                "license_status": "UNKNOWN",
                "iso_status": "UNKNOWN",
                "industry_cert_status": "UNKNOWN",
                "approved_by": None,
                "approved_at": None,
                "remark": None,
            }
        return {
            "id": profile.id,
            "tenant_id": profile.tenant_id,
            "vendor_id": profile.vendor_id,
            "vendor_code": vendor.supplier_code,
            "vendor_name": vendor.supplier_name,
            "admission_status": profile.admission_status,
            "cooperation_status": profile.cooperation_status,
            "is_related_party": bool(profile.is_related_party),
            "related_party_type": profile.related_party_type,
            "related_party_note": profile.related_party_note,
            "business_license_expiry": profile.business_license_expiry,
            "iso_cert_expiry": profile.iso_cert_expiry,
            "industry_cert_expiry": profile.industry_cert_expiry,
            "qualification_remark": profile.qualification_remark,
            "last_annual_review_date": profile.last_annual_review_date,
            "next_annual_review_date": profile.next_annual_review_date,
            "license_status": cert_expiry_status(
                profile.business_license_expiry, today=today, warn_days=warn_days
            ),
            "iso_status": cert_expiry_status(
                profile.iso_cert_expiry, today=today, warn_days=warn_days
            ),
            "industry_cert_status": cert_expiry_status(
                profile.industry_cert_expiry, today=today, warn_days=warn_days
            ),
            "approved_by": profile.approved_by,
            "approved_at": profile.approved_at,
            "remark": profile.remark,
        }

    # ------------------------------------------------------------------
    # 评分 / 红黑榜
    # ------------------------------------------------------------------
    def evaluate_period(
        self,
        *,
        period_type: str,
        period_key: str,
        vendor_ids: Optional[Sequence[int]] = None,
    ) -> Dict[str, Any]:
        start, end = parse_period(period_type, period_key)
        rows = evaluate_all(
            self.db,
            tenant_id=self.tenant_id,
            period_type=period_type.upper(),
            period_key=period_key,
            period_start=start,
            period_end=end,
            weight_cfg=self._get_weight_row(),
            calculated_by=self.user.id,
            vendor_ids=vendor_ids,
        )
        return {
            "period_type": period_type.upper(),
            "period_key": period_key,
            "count": len(rows),
            "items": [self._score_payload(r) for r in rows],
        }

    def leaderboard(self, *, period_type: str, period_key: str) -> Dict[str, Any]:
        rows = (
            self.db.query(SupplierPerfPeriodScore)
            .filter(
                SupplierPerfPeriodScore.tenant_id == self.tenant_id,
                SupplierPerfPeriodScore.period_type == period_type.upper(),
                SupplierPerfPeriodScore.period_key == period_key,
            )
            .order_by(
                SupplierPerfPeriodScore.overall_score.desc(),
                SupplierPerfPeriodScore.vendor_id.asc(),
            )
            .all()
        )
        items = [self._score_payload(r) for r in rows]
        buckets = build_leaderboard_buckets(items)
        summary = {
            "total": len(items),
            "grade_a": sum(1 for i in items if i["grade"] == "A"),
            "grade_b": sum(1 for i in items if i["grade"] == "B"),
            "grade_c": sum(1 for i in items if i["grade"] == "C"),
            "grade_d": sum(1 for i in items if i["grade"] == "D"),
        }
        return {
            "period_type": period_type.upper(),
            "period_key": period_key,
            "red_list": buckets["red_list"],
            "black_list": buckets["black_list"],
            "all": buckets["all"],
            "summary": summary,
        }

    def _score_payload(self, row: SupplierPerfPeriodScore) -> Dict[str, Any]:
        vendor = self.db.query(Vendor).filter(Vendor.id == row.vendor_id).first()
        profile = (
            self.db.query(SupplierPerfProfile)
            .filter(
                SupplierPerfProfile.tenant_id == self.tenant_id,
                SupplierPerfProfile.vendor_id == row.vendor_id,
            )
            .first()
        )
        return {
            "id": row.id,
            "vendor_id": row.vendor_id,
            "vendor_code": vendor.supplier_code if vendor else None,
            "vendor_name": vendor.supplier_name if vendor else None,
            "period_type": row.period_type,
            "period_key": row.period_key,
            "otd_rate": to_float(row.otd_rate) or 0.0,
            "avg_delay_days": to_float(row.avg_delay_days) or 0.0,
            "iqc_pass_rate": to_float(row.iqc_pass_rate) or 0.0,
            "claim_count": int(row.claim_count or 0),
            "rework_count": int(row.rework_count or 0),
            "price_score": to_float(row.price_score) or 0.0,
            "response_score": to_float(row.response_score) or 0.0,
            "overall_score": to_float(row.overall_score) or 0.0,
            "grade": row.grade,
            "rank_no": row.rank_no,
            "total_orders": int(row.total_orders or 0),
            "is_related_party": bool(profile.is_related_party) if profile else False,
            "cooperation_status": profile.cooperation_status if profile else "ACTIVE",
        }

    # ------------------------------------------------------------------
    # IPO 核查
    # ------------------------------------------------------------------
    def ipo_concentration(
        self, *, period_type: str, period_key: str, top_n: int = 10
    ) -> Dict[str, Any]:
        start, end = parse_period(period_type, period_key)
        return build_concentration_view(
            self.db,
            tenant_id=self.tenant_id,
            start=start,
            end=end,
            weight_cfg=self._get_weight_row(),
            top_n=top_n,
        )

    def ipo_related_parties(
        self, *, period_type: str, period_key: str
    ) -> Dict[str, Any]:
        start, end = parse_period(period_type, period_key)
        return related_party_purchase_summary(
            self.db, tenant_id=self.tenant_id, start=start, end=end
        )

    def ipo_price_anomalies(
        self, *, period_type: str, period_key: str
    ) -> Dict[str, Any]:
        start, end = parse_period(period_type, period_key)
        return price_anomaly_view(
            self.db,
            tenant_id=self.tenant_id,
            start=start,
            end=end,
            weight_cfg=self._get_weight_row(),
        )

    def export_ipo_csv(
        self, *, period_type: str, period_key: str, top_n: int = 10
    ) -> List[List[Any]]:
        concentration = self.ipo_concentration(
            period_type=period_type, period_key=period_key, top_n=top_n
        )
        related = self.ipo_related_parties(
            period_type=period_type, period_key=period_key
        )
        anomalies = self.ipo_price_anomalies(
            period_type=period_type, period_key=period_key
        )
        return export_ipo_csv_rows(concentration, related, anomalies)
