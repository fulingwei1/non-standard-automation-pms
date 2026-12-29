# -*- coding: utf-8 -*-
"""绩效权重与 IPO 红线配置读写。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.supplier_performance import SupplierPerfWeightConfig
from app.models.user import User
from app.services.supplier_performance.defaults import (
    DEFAULT_CERT_WARN_DAYS,
    DEFAULT_GRADE_A_MIN,
    DEFAULT_GRADE_B_MIN,
    DEFAULT_GRADE_C_MIN,
    DEFAULT_IQC_WEIGHT,
    DEFAULT_OTD_WEIGHT,
    DEFAULT_PRICE_ANOMALY_RATIO,
    DEFAULT_PRICE_WEIGHT,
    DEFAULT_RESPONSE_WEIGHT,
    DEFAULT_SINGLE_VENDOR_REDLINE_PCT,
    DEFAULT_TOP5_REDLINE_PCT,
)
from app.services.supplier_performance.helpers import to_float

_ALLOWED_KEYS = {
    "otd_weight",
    "iqc_weight",
    "price_weight",
    "response_weight",
    "grade_a_min",
    "grade_b_min",
    "grade_c_min",
    "single_vendor_redline_pct",
    "top5_redline_pct",
    "cert_warn_days",
    "price_anomaly_ratio",
    "remark",
}


def default_weight_payload(tenant_id: int) -> Dict[str, Any]:
    return {
        "id": None,
        "tenant_id": tenant_id,
        "otd_weight": float(DEFAULT_OTD_WEIGHT),
        "iqc_weight": float(DEFAULT_IQC_WEIGHT),
        "price_weight": float(DEFAULT_PRICE_WEIGHT),
        "response_weight": float(DEFAULT_RESPONSE_WEIGHT),
        "grade_a_min": float(DEFAULT_GRADE_A_MIN),
        "grade_b_min": float(DEFAULT_GRADE_B_MIN),
        "grade_c_min": float(DEFAULT_GRADE_C_MIN),
        "single_vendor_redline_pct": float(DEFAULT_SINGLE_VENDOR_REDLINE_PCT),
        "top5_redline_pct": float(DEFAULT_TOP5_REDLINE_PCT),
        "cert_warn_days": DEFAULT_CERT_WARN_DAYS,
        "price_anomaly_ratio": float(DEFAULT_PRICE_ANOMALY_RATIO),
        "remark": None,
    }


def weight_payload(row: SupplierPerfWeightConfig) -> Dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "otd_weight": to_float(row.otd_weight),
        "iqc_weight": to_float(row.iqc_weight),
        "price_weight": to_float(row.price_weight),
        "response_weight": to_float(row.response_weight),
        "grade_a_min": to_float(row.grade_a_min),
        "grade_b_min": to_float(row.grade_b_min),
        "grade_c_min": to_float(row.grade_c_min),
        "single_vendor_redline_pct": to_float(row.single_vendor_redline_pct),
        "top5_redline_pct": to_float(row.top5_redline_pct),
        "cert_warn_days": int(row.cert_warn_days or DEFAULT_CERT_WARN_DAYS),
        "price_anomaly_ratio": to_float(row.price_anomaly_ratio),
        "remark": row.remark,
    }


def get_weight_row(
    db: Session, tenant_id: int
) -> Optional[SupplierPerfWeightConfig]:
    return (
        db.query(SupplierPerfWeightConfig)
        .filter(SupplierPerfWeightConfig.tenant_id == tenant_id)
        .first()
    )


def get_weight_config(db: Session, tenant_id: int) -> Dict[str, Any]:
    row = get_weight_row(db, tenant_id)
    if row is None:
        return default_weight_payload(tenant_id)
    return weight_payload(row)


def upsert_weight_config(
    db: Session, user: User, tenant_id: int, payload: Dict[str, Any]
) -> Dict[str, Any]:
    row = get_weight_row(db, tenant_id)
    if row is None:
        row = SupplierPerfWeightConfig(tenant_id=tenant_id)
        db.add(row)
        for key, value in default_weight_payload(tenant_id).items():
            if key in ("id", "tenant_id", "remark"):
                continue
            setattr(row, key, value)
    for key, value in payload.items():
        if key in _ALLOWED_KEYS and value is not None:
            setattr(row, key, value)
    row.updated_by = user.id
    db.commit()
    db.refresh(row)
    return weight_payload(row)
