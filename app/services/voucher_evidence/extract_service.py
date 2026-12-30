# -*- coding: utf-8 -*-
"""从系统内发货签收、验收单、合同、销售发票抽取证据索引。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.assembly_shipping import ShipmentOrder
from app.models.sales.contracts import Contract
from app.models.sales.invoices import Invoice
from app.models.user import User
from app.services.voucher_evidence.constants import (
    EVIDENCE_ACCEPTANCE_CERT,
    EVIDENCE_CONTRACT,
    EVIDENCE_INVOICE,
    EVIDENCE_LOGISTICS_SIGN,
    SOURCE_ACCEPTANCE,
    SOURCE_CONTRACT,
    SOURCE_INVOICE,
    SOURCE_SHIPMENT,
)
from app.services.voucher_evidence.evidence_service import create_evidence


def _period_of(d: Optional[date]) -> Optional[str]:
    if not d:
        return None
    return f"{d.year:04d}-{d.month:02d}"


def extract_from_system(
    db: Session,
    user: User,
    *,
    period: Optional[str] = None,
) -> Dict[str, Any]:
    """抽取发货签收 / 验收 / 合同 / 发票为外部证据索引。"""
    tenant_id = user.tenant_id
    counts = {
        "logistics_sign": 0,
        "acceptance_cert": 0,
        "contract": 0,
        "invoice": 0,
    }

    # 物流签收
    ship_q = db.query(ShipmentOrder).filter(
        ShipmentOrder.tenant_id == tenant_id,
        ShipmentOrder.signed_at.isnot(None),
    )
    for ship in ship_q.all():
        signed_day = ship.signed_at.date() if ship.signed_at else None
        if period and _period_of(signed_day) != period:
            continue
        create_evidence(
            db,
            user,
            {
                "evidence_type": EVIDENCE_LOGISTICS_SIGN,
                "external_ref_no": ship.tracking_no or ship.shipment_no,
                "counterparty_name": ship.signed_by_name,
                "amount": Decimal("0"),
                "evidence_date": signed_day or date.today(),
                "period": _period_of(signed_day),
                "project_id": ship.project_id,
                "source_ref_table": "shipment_orders",
                "source_ref_id": ship.id,
                "attachment_no": ship.shipment_no,
                "remark": f"承运商={ship.carrier_name or ''}",
            },
            source_system=SOURCE_SHIPMENT,
        )
        counts["logistics_sign"] += 1

    # 客户签章验收单
    acc_q = db.query(AcceptanceOrder).filter(
        AcceptanceOrder.tenant_id == tenant_id,
        AcceptanceOrder.customer_signed_at.isnot(None),
    )
    for acc in acc_q.all():
        signed_day = (
            acc.customer_signed_at.date()
            if hasattr(acc.customer_signed_at, "date")
            else acc.customer_signed_at
        )
        if period and _period_of(signed_day) != period:
            continue
        ext_no = getattr(acc, "order_no", None) or f"ACC-{acc.id}"
        create_evidence(
            db,
            user,
            {
                "evidence_type": EVIDENCE_ACCEPTANCE_CERT,
                "external_ref_no": str(ext_no),
                "counterparty_name": None,
                "amount": Decimal(str(getattr(acc, "amount", 0) or 0)),
                "evidence_date": signed_day or date.today(),
                "period": _period_of(signed_day),
                "project_id": getattr(acc, "project_id", None),
                "source_ref_table": "acceptance_orders",
                "source_ref_id": acc.id,
                "attachment_url": getattr(acc, "customer_signed_file_path", None),
                "attachment_no": str(ext_no),
            },
            source_system=SOURCE_ACCEPTANCE,
        )
        counts["acceptance_cert"] += 1

    # 正式合同
    contract_q = db.query(Contract).filter(Contract.tenant_id == tenant_id)
    for c in contract_q.all():
        d = c.signing_date or c.effective_date
        if period and _period_of(d) != period:
            continue
        if not d:
            continue
        create_evidence(
            db,
            user,
            {
                "evidence_type": EVIDENCE_CONTRACT,
                "external_ref_no": c.customer_contract_no or c.contract_code,
                "counterparty_name": None,
                "amount": Decimal(str(c.total_amount or 0)),
                "evidence_date": d,
                "period": _period_of(d),
                "project_id": c.project_id,
                "source_ref_table": "contracts",
                "source_ref_id": c.id,
                "attachment_no": c.contract_code,
            },
            source_system=SOURCE_CONTRACT,
        )
        counts["contract"] += 1

    # 销售发票
    inv_q = db.query(Invoice).filter(Invoice.tenant_id == tenant_id)
    for inv in inv_q.all():
        d = inv.issue_date
        if period and _period_of(d) != period:
            continue
        if not d:
            continue
        create_evidence(
            db,
            user,
            {
                "evidence_type": EVIDENCE_INVOICE,
                "external_ref_no": inv.invoice_code,
                "counterparty_name": inv.buyer_name,
                "amount": Decimal(str(inv.total_amount or inv.amount or 0)),
                "evidence_date": d,
                "period": _period_of(d),
                "project_id": inv.project_id,
                "source_ref_table": "invoices",
                "source_ref_id": inv.id,
                "attachment_no": inv.invoice_code,
            },
            source_system=SOURCE_INVOICE,
        )
        counts["invoice"] += 1

    db.commit()
    return {"extracted": counts, "period": period}
