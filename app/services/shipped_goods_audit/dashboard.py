# -*- coding: utf-8 -*-
"""发出商品审计工作台汇总。"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.shipped_goods_audit import (
    ConfirmationLetter,
    ShippedGoodsLedger,
    SgaStockCountVariance,
)
from app.schemas.shipped_goods_audit import DashboardSummaryResponse
from app.services.shipped_goods_audit.ledger import OPEN_STATUSES


def get_summary(db: Session, tenant_id: int | None) -> DashboardSummaryResponse:
    ledger_q = db.query(ShippedGoodsLedger).filter(
        ShippedGoodsLedger.is_active.is_(True),
        ShippedGoodsLedger.status.in_(OPEN_STATUSES),
    )
    letter_q = db.query(ConfirmationLetter).filter(
        ConfirmationLetter.reply_status == "PENDING"
    )
    variance_q = db.query(SgaStockCountVariance).filter(
        SgaStockCountVariance.status.in_(["PENDING_WAREHOUSE", "PENDING_FINANCE"])
    )
    if tenant_id is not None:
        ledger_q = ledger_q.filter(ShippedGoodsLedger.tenant_id == tenant_id)
        letter_q = letter_q.filter(ConfirmationLetter.tenant_id == tenant_id)
        variance_q = variance_q.filter(SgaStockCountVariance.tenant_id == tenant_id)

    total_amount = ledger_q.with_entities(
        func.coalesce(func.sum(ShippedGoodsLedger.book_amount), 0)
    ).scalar()
    overdue_180 = ledger_q.filter(
        ShippedGoodsLedger.overdue_level.in_(["D180", "D365"])
    ).count()
    open_count = ledger_q.count()
    demo_count = ledger_q.filter(
        ShippedGoodsLedger.demo_reminder_status.in_(["RECALL_DUE", "CONVERT_SALES"])
    ).count()
    pending_reply = (
        letter_q.with_entities(ConfirmationLetter.customer_name).distinct().count()
    )
    pending_variance_amount = variance_q.with_entities(
        func.coalesce(func.sum(SgaStockCountVariance.total_diff_amount), 0)
    ).scalar()

    return DashboardSummaryResponse(
        shipped_goods_total_amount=Decimal(str(total_amount or 0)),
        overdue_180_count=overdue_180,
        pending_reply_customers=pending_reply,
        pending_variance_amount=Decimal(str(pending_variance_amount or 0)),
        open_ledger_count=open_count,
        demo_reminder_count=demo_count,
    )
