# -*- coding: utf-8 -*-
"""缺证红灯清单导出 CSV / JSON。"""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.voucher_evidence import VoucherEvidenceMatch
from app.services.voucher_evidence.constants import STATUS_OPEN
from app.services.voucher_evidence.match_engine import serialize_match


def _open_red_flags(
    db: Session,
    tenant_id: int,
    *,
    period: Optional[str] = None,
    red_flag: Optional[str] = None,
) -> List[Dict[str, Any]]:
    q = db.query(VoucherEvidenceMatch).filter(
        VoucherEvidenceMatch.tenant_id == tenant_id,
        VoucherEvidenceMatch.status == STATUS_OPEN,
        VoucherEvidenceMatch.primary_red_flag.isnot(None),
    )
    if period:
        q = q.filter(VoucherEvidenceMatch.period == period)
    if red_flag:
        q = q.filter(VoucherEvidenceMatch.primary_red_flag == red_flag)
    return [serialize_match(r) for r in q.order_by(VoucherEvidenceMatch.id).all()]


def export_json(
    db: Session,
    tenant_id: int,
    *,
    period: Optional[str] = None,
    red_flag: Optional[str] = None,
) -> str:
    items = _open_red_flags(db, tenant_id, period=period, red_flag=red_flag)
    return json.dumps(
        {"total": len(items), "items": items},
        ensure_ascii=False,
        indent=2,
    )


def export_csv(
    db: Session,
    tenant_id: int,
    *,
    period: Optional[str] = None,
    red_flag: Optional[str] = None,
) -> str:
    items = _open_red_flags(db, tenant_id, period=period, red_flag=red_flag)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "match_no",
            "period",
            "voucher_no",
            "voucher_type",
            "voucher_date",
            "voucher_amount",
            "voucher_counterparty",
            "primary_red_flag",
            "red_flag_types",
            "amount_variance",
            "evidence_id",
            "status",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item.get("match_no"),
                item.get("period"),
                item.get("voucher_no"),
                item.get("voucher_type"),
                item.get("voucher_date"),
                item.get("voucher_amount"),
                item.get("voucher_counterparty"),
                item.get("primary_red_flag"),
                "|".join(item.get("red_flag_types") or []),
                item.get("amount_variance"),
                item.get("evidence_id"),
                item.get("status"),
            ]
        )
    return buf.getvalue()
