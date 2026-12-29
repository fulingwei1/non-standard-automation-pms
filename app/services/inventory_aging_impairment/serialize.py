"""底稿与呆滞料序列化。"""

from __future__ import annotations

from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models.inventory_aging_impairment import (
    InvAgingLine,
    InvAgingWorksheet,
    InvStaleItem,
)
from app.services.inventory_aging_impairment.rules import (
    BUCKET_LABELS,
    CLASS_LABELS,
    DISPOSAL_ADVICE,
    STALE_REASONS,
    money,
    summarize_buckets,
)

LOCKED = {"CONFIRMED", "LOCKED"}


def dec(value: Any) -> str:
    if value is None:
        return ""
    return str(money(value))


def serialize_line(ln: InvAgingLine) -> Dict[str, Any]:
    return {
        "id": ln.id,
        "material_id": ln.material_id,
        "material_code": ln.material_code,
        "material_name": ln.material_name,
        "inventory_class": ln.inventory_class,
        "inventory_class_label": CLASS_LABELS.get(
            ln.inventory_class, ln.inventory_class
        ),
        "location": ln.location,
        "batch_number": ln.batch_number,
        "quantity": str(ln.quantity),
        "unit_cost": dec(ln.unit_cost),
        "book_cost": dec(ln.book_cost),
        "nrv": dec(ln.nrv) if ln.nrv is not None else None,
        "inbound_date": ln.inbound_date.isoformat() if ln.inbound_date else None,
        "last_issue_date": (
            ln.last_issue_date.isoformat() if ln.last_issue_date else None
        ),
        "aging_days": ln.aging_days,
        "aging_bucket": ln.aging_bucket,
        "aging_bucket_label": BUCKET_LABELS.get(ln.aging_bucket, ln.aging_bucket),
        "rate": str(ln.rate),
        "method": ln.method,
        "provision": dec(ln.provision),
        "net_amount": dec(ln.net_amount),
        "is_stale": bool(ln.is_stale),
        "stale_reason": ln.stale_reason,
        "stale_reason_label": STALE_REASONS.get(ln.stale_reason, ""),
        "disposal_advice": ln.disposal_advice,
        "disposal_advice_label": DISPOSAL_ADVICE.get(ln.disposal_advice, ""),
    }


def serialize_worksheet(
    db: Session, ws: InvAgingWorksheet, *, include_lines: bool = True
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id": ws.id,
        "period": ws.period,
        "version": ws.version,
        "as_of_date": ws.as_of_date.isoformat() if ws.as_of_date else None,
        "status": ws.status,
        "maker_id": ws.maker_id,
        "reviewer_id": ws.reviewer_id,
        "fingerprint": ws.fingerprint,
        "total_book_cost": dec(ws.total_book_cost),
        "total_provision": dec(ws.total_provision),
        "total_net": dec(ws.total_net),
        "line_count": ws.line_count,
        "stale_count": ws.stale_count,
        "confirmed_at": ws.confirmed_at.isoformat() if ws.confirmed_at else None,
        "note": ws.note or "",
        "locked": ws.status in LOCKED,
    }
    if include_lines:
        lines = (
            db.query(InvAgingLine)
            .filter_by(worksheet_id=ws.id, tenant_id=ws.tenant_id)
            .order_by(InvAgingLine.id)
            .all()
        )
        payload["lines"] = [serialize_line(ln) for ln in lines]
        payload["buckets"] = summarize_buckets(
            [
                {
                    "aging_bucket": ln.aging_bucket,
                    "book_cost": ln.book_cost,
                    "provision": ln.provision,
                    "net_amount": ln.net_amount,
                }
                for ln in lines
            ]
        )
    return payload


def serialize_stale(item: InvStaleItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "period": item.period,
        "worksheet_id": item.worksheet_id,
        "material_code": item.material_code,
        "material_name": item.material_name,
        "inventory_class": item.inventory_class,
        "inventory_class_label": CLASS_LABELS.get(
            item.inventory_class, item.inventory_class
        ),
        "location": item.location,
        "batch_number": item.batch_number,
        "quantity": str(item.quantity),
        "book_cost": dec(item.book_cost),
        "aging_days": item.aging_days,
        "aging_bucket": item.aging_bucket,
        "aging_bucket_label": BUCKET_LABELS.get(
            item.aging_bucket, item.aging_bucket
        ),
        "stale_reason": item.stale_reason,
        "stale_reason_label": STALE_REASONS.get(item.stale_reason, ""),
        "disposal_advice": item.disposal_advice,
        "disposal_advice_label": DISPOSAL_ADVICE.get(item.disposal_advice, ""),
        "status": item.status,
        "owner_id": item.owner_id,
        "note": item.note or "",
    }
