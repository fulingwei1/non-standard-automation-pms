# -*- coding: utf-8 -*-
"""凭证外部证据勾稽看板 KPI。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.voucher_evidence import VoucherEvidenceMatch
from app.services.voucher_evidence.constants import (
    FLAG_AMOUNT_MISMATCH,
    FLAG_COUNTERPARTY_MISMATCH,
    FLAG_DATE_ANOMALY,
    FLAG_DUPLICATE_EVIDENCE,
    FLAG_MISSING_EVIDENCE,
    STATUS_CLEARED,
    STATUS_MANUALLY_VERIFIED,
    STATUS_OPEN,
)


def summary(
    db: Session, tenant_id: int, *, period: Optional[str] = None
) -> Dict[str, Any]:
    base = db.query(VoucherEvidenceMatch).filter(
        VoucherEvidenceMatch.tenant_id == tenant_id
    )
    if period:
        base = base.filter(VoucherEvidenceMatch.period == period)

    total = base.count()
    cleared = base.filter(
        VoucherEvidenceMatch.status.in_([STATUS_CLEARED, STATUS_MANUALLY_VERIFIED])
    ).count()
    completeness = round((cleared / total * 100), 2) if total else 100.0

    def _count_flag(flag: str) -> int:
        q = db.query(func.count(VoucherEvidenceMatch.id)).filter(
            VoucherEvidenceMatch.tenant_id == tenant_id,
            VoucherEvidenceMatch.status == STATUS_OPEN,
            VoucherEvidenceMatch.primary_red_flag == flag,
        )
        if period:
            q = q.filter(VoucherEvidenceMatch.period == period)
        return q.scalar() or 0

    missing = _count_flag(FLAG_MISSING_EVIDENCE)
    counterparty = _count_flag(FLAG_COUNTERPARTY_MISMATCH)
    amount = _count_flag(FLAG_AMOUNT_MISMATCH)
    date_anomaly = _count_flag(FLAG_DATE_ANOMALY)
    duplicate = _count_flag(FLAG_DUPLICATE_EVIDENCE)

    return {
        "period": period,
        "total_matches": total,
        "cleared_matches": cleared,
        "evidence_completeness_pct": completeness,
        "missing_evidence_count": missing,
        "counterparty_mismatch_count": counterparty,
        "amount_or_date_anomaly_count": amount + date_anomaly,
        "amount_mismatch_count": amount,
        "date_anomaly_count": date_anomaly,
        "duplicate_evidence_count": duplicate,
        "open_red_flag_count": missing
        + counterparty
        + amount
        + date_anomaly
        + duplicate,
    }
