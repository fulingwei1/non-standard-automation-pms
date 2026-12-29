# -*- coding: utf-8 -*-
"""IPO 监盘底稿导出（CSV / JSON / ZIP）。"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models.shipped_goods_audit import (
    ConfirmationCampaign,
    ConfirmationLetter,
    ShippedGoodsLedger,
    SgaStockCountApprovalLog,
    SgaStockCountLine,
    SgaStockCountTask,
    SgaStockCountVariance,
)


def _json_default(value: Any):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _ledger_rows(db: Session, tenant_id: int | None) -> list[dict]:
    q = db.query(ShippedGoodsLedger).filter(ShippedGoodsLedger.is_active.is_(True))
    if tenant_id is not None:
        q = q.filter(ShippedGoodsLedger.tenant_id == tenant_id)
    rows = q.order_by(ShippedGoodsLedger.id.asc()).all()
    return [
        {
            "ledger_no": r.ledger_no,
            "equipment_name": r.equipment_name,
            "customer_name": r.customer_name,
            "book_amount": r.book_amount,
            "status": r.status,
            "ship_date": r.ship_date,
            "receive_date": r.receive_date,
            "site_address": r.site_address,
            "site_keeper": r.site_keeper,
            "site_days": r.site_days,
            "overdue_level": r.overdue_level,
            "is_demo_loan": r.is_demo_loan,
            "demo_reminder_status": r.demo_reminder_status,
            "final_accept_date": r.final_accept_date,
            "write_off_amount": r.write_off_amount,
        }
        for r in rows
    ]


def _letter_rows(db: Session, tenant_id: int | None) -> list[dict]:
    q = db.query(ConfirmationLetter)
    if tenant_id is not None:
        q = q.filter(ConfirmationLetter.tenant_id == tenant_id)
    rows = q.order_by(ConfirmationLetter.id.asc()).all()
    return [
        {
            "letter_no": r.letter_no,
            "campaign_id": r.campaign_id,
            "customer_name": r.customer_name,
            "send_date": r.send_date,
            "reply_status": r.reply_status,
            "reply_date": r.reply_date,
            "book_amount": r.book_amount,
            "confirmed_amount": r.confirmed_amount,
            "mismatch_note": r.mismatch_note,
            "alternative_evidence": r.alternative_evidence,
        }
        for r in rows
    ]


def _count_rows(db: Session, tenant_id: int | None) -> list[dict]:
    q = db.query(SgaStockCountLine)
    if tenant_id is not None:
        q = q.filter(SgaStockCountLine.tenant_id == tenant_id)
    rows = q.order_by(SgaStockCountLine.id.asc()).all()
    return [
        {
            "task_id": r.task_id,
            "material_code": r.material_code,
            "material_name": r.material_name,
            "location": r.location,
            "book_qty": r.book_qty,
            "counted_qty": r.counted_qty,
            "unit_cost": r.unit_cost,
            "diff_qty": r.diff_qty,
            "diff_amount": r.diff_amount,
        }
        for r in rows
    ]


def _variance_rows(db: Session, tenant_id: int | None) -> list[dict]:
    q = db.query(SgaStockCountVariance)
    if tenant_id is not None:
        q = q.filter(SgaStockCountVariance.tenant_id == tenant_id)
    rows = q.order_by(SgaStockCountVariance.id.asc()).all()
    return [
        {
            "variance_no": r.variance_no,
            "task_id": r.task_id,
            "total_diff_amount": r.total_diff_amount,
            "status": r.status,
            "warehouse_reviewer_id": r.warehouse_reviewer_id,
            "finance_approver_id": r.finance_approver_id,
            "reject_reason": r.reject_reason,
        }
        for r in rows
    ]


def build_workpaper_payload(db: Session, tenant_id: int | None) -> dict:
    campaigns = db.query(ConfirmationCampaign)
    tasks = db.query(SgaStockCountTask)
    logs = db.query(SgaStockCountApprovalLog)
    if tenant_id is not None:
        campaigns = campaigns.filter(ConfirmationCampaign.tenant_id == tenant_id)
        tasks = tasks.filter(SgaStockCountTask.tenant_id == tenant_id)
        logs = logs.filter(SgaStockCountApprovalLog.tenant_id == tenant_id)
    return {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "ledgers": _ledger_rows(db, tenant_id),
        "campaigns": [
            {
                "campaign_no": c.campaign_no,
                "title": c.title,
                "balance_sheet_date": c.balance_sheet_date,
                "status": c.status,
            }
            for c in campaigns.order_by(ConfirmationCampaign.id.asc()).all()
        ],
        "letters": _letter_rows(db, tenant_id),
        "count_tasks": [
            {
                "task_no": t.task_no,
                "title": t.title,
                "count_type": t.count_type,
                "count_date": t.count_date,
                "status": t.status,
                "warehouse_name": t.warehouse_name,
            }
            for t in tasks.order_by(SgaStockCountTask.id.asc()).all()
        ],
        "count_lines": _count_rows(db, tenant_id),
        "variances": _variance_rows(db, tenant_id),
        "approval_logs": [
            {
                "variance_id": log.variance_id,
                "actor_id": log.actor_id,
                "action": log.action,
                "from_status": log.from_status,
                "to_status": log.to_status,
                "note": log.note,
                "created_at": log.created_at,
            }
            for log in logs.order_by(SgaStockCountApprovalLog.id.asc()).all()
        ],
    }


def to_csv_bytes(rows: list[dict], fieldnames: list[str]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {k: _json_default(row.get(k)) if row.get(k) is not None else "" for k in fieldnames}
        )
    return buf.getvalue().encode("utf-8-sig")


def export_json(db: Session, tenant_id: int | None) -> bytes:
    payload = build_workpaper_payload(db, tenant_id)
    return json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default).encode(
        "utf-8"
    )


def export_csv_bundle(db: Session, tenant_id: int | None) -> bytes:
    """ZIP 内含多张 CSV 底稿。"""
    payload = build_workpaper_payload(db, tenant_id)
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "ledgers.csv",
            to_csv_bytes(
                payload["ledgers"],
                [
                    "ledger_no",
                    "equipment_name",
                    "customer_name",
                    "book_amount",
                    "status",
                    "ship_date",
                    "receive_date",
                    "site_address",
                    "site_keeper",
                    "site_days",
                    "overdue_level",
                    "is_demo_loan",
                    "demo_reminder_status",
                    "final_accept_date",
                    "write_off_amount",
                ],
            ),
        )
        zf.writestr(
            "confirmation_letters.csv",
            to_csv_bytes(
                payload["letters"],
                [
                    "letter_no",
                    "campaign_id",
                    "customer_name",
                    "send_date",
                    "reply_status",
                    "reply_date",
                    "book_amount",
                    "confirmed_amount",
                    "mismatch_note",
                    "alternative_evidence",
                ],
            ),
        )
        zf.writestr(
            "stock_count_lines.csv",
            to_csv_bytes(
                payload["count_lines"],
                [
                    "task_id",
                    "material_code",
                    "material_name",
                    "location",
                    "book_qty",
                    "counted_qty",
                    "unit_cost",
                    "diff_qty",
                    "diff_amount",
                ],
            ),
        )
        zf.writestr(
            "variances.csv",
            to_csv_bytes(
                payload["variances"],
                [
                    "variance_no",
                    "task_id",
                    "total_diff_amount",
                    "status",
                    "warehouse_reviewer_id",
                    "finance_approver_id",
                    "reject_reason",
                ],
            ),
        )
        zf.writestr(
            "workpaper.json",
            json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default).encode(
                "utf-8"
            ),
        )
    return mem.getvalue()
