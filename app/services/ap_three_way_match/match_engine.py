"""三单匹配引擎：PO ↔ 入库合格量 ↔ 供应商发票。"""

import json
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.ap_three_way_match import (
    ApExceptionApproval,
    ApMatchRecord,
    ApMatchVariance,
    ApVendorInvoice,
)
from app.models.purchase import GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem
from app.models.user import User
from app.services.ap_three_way_match import config_service
from app.services.ap_three_way_match.constants import (
    EXCEPTION_APPROVED,
    EXCEPTION_PREPAY,
    INVOICE_STATUS_MATCHED,
    INVOICE_STATUS_MISMATCH_BLOCKED,
    INVOICE_STATUS_PENDING_MATCH,
    MATCH_MATCHED,
    MATCH_MISMATCH_BLOCKED,
    MATCH_PENDING,
)
from app.services.ap_three_way_match.numbers import next_no
from app.services.ap_three_way_match.rules import LineSnapshot, evaluate_three_way_match


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _receipt_qty_by_material(
    db: Session, tenant_id: int, purchase_order_id: int
) -> Dict[str, Decimal]:
    """汇总合格入库数量（扣减退货/不合格：使用 qualified_qty）。"""
    rows = (
        db.query(GoodsReceiptItem)
        .join(GoodsReceipt, GoodsReceiptItem.receipt_id == GoodsReceipt.id)
        .filter(
            GoodsReceipt.order_id == purchase_order_id,
            GoodsReceipt.tenant_id == tenant_id,
        )
        .all()
    )
    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in rows:
        code = item.material_code or ""
        qualified = Decimal(str(item.qualified_qty or 0))
        rejected = Decimal(str(item.rejected_qty or 0))
        # 合格量已是净额；若误记含不合格则再扣减
        net = qualified if qualified > 0 else Decimal(str(item.received_qty or 0)) - rejected
        if net < 0:
            net = Decimal("0")
        totals[code] += net
    return totals


def _po_lines(db: Session, purchase_order_id: int) -> List[PurchaseOrderItem]:
    return (
        db.query(PurchaseOrderItem)
        .filter(PurchaseOrderItem.order_id == purchase_order_id)
        .order_by(PurchaseOrderItem.item_no)
        .all()
    )


def _build_line_snapshots(
    po_items: List[PurchaseOrderItem],
    invoice: ApVendorInvoice,
    receipt_map: Dict[str, Decimal],
) -> List[LineSnapshot]:
    po_by_code = {i.material_code: i for i in po_items}
    snapshots: List[LineSnapshot] = []
    seen = set()
    for line in invoice.lines or []:
        code = line.material_code
        seen.add(code)
        po_item = po_by_code.get(code)
        snapshots.append(
            LineSnapshot(
                material_code=code,
                po_qty=Decimal(str(po_item.quantity)) if po_item else Decimal("0"),
                receipt_qty=Decimal(str(receipt_map.get(code, 0))),
                invoice_qty=Decimal(str(line.quantity or 0)),
                po_unit_price=Decimal(str(po_item.unit_price)) if po_item else Decimal("0"),
                invoice_unit_price=Decimal(str(line.unit_price or 0)),
            )
        )
    for code, po_item in po_by_code.items():
        if code in seen:
            continue
        if receipt_map.get(code) or Decimal(str(po_item.quantity or 0)) > 0:
            snapshots.append(
                LineSnapshot(
                    material_code=code,
                    po_qty=Decimal(str(po_item.quantity or 0)),
                    receipt_qty=Decimal(str(receipt_map.get(code, 0))),
                    invoice_qty=Decimal("0"),
                    po_unit_price=Decimal(str(po_item.unit_price or 0)),
                    invoice_unit_price=Decimal("0"),
                )
            )
    return snapshots


def _has_prepay_approval(db: Session, tenant_id: int, invoice_id: int) -> bool:
    row = (
        db.query(ApExceptionApproval)
        .filter(
            ApExceptionApproval.tenant_id == tenant_id,
            ApExceptionApproval.invoice_id == invoice_id,
            ApExceptionApproval.exception_type == EXCEPTION_PREPAY,
            ApExceptionApproval.status == EXCEPTION_APPROVED,
        )
        .first()
    )
    return row is not None


def _persist_variances(
    db: Session, tenant_id: int, match_id: int, variances
) -> None:
    for item in variances:
        db.add(
            ApMatchVariance(
                tenant_id=tenant_id,
                match_id=match_id,
                variance_type=item.variance_type,
                material_code=item.material_code,
                po_qty=item.po_qty,
                receipt_qty=item.receipt_qty,
                invoice_qty=item.invoice_qty,
                po_unit_price=item.po_unit_price,
                invoice_unit_price=item.invoice_unit_price,
                variance_qty=item.variance_qty,
                variance_amount=item.variance_amount,
                message=item.message,
            )
        )


def run_match(
    db: Session,
    user: User,
    invoice_id: int,
    purchase_order_id: Optional[int] = None,
) -> ApMatchRecord:
    tenant_id = user.tenant_id
    invoice = (
        db.query(ApVendorInvoice)
        .options(joinedload(ApVendorInvoice.lines))
        .filter(
            ApVendorInvoice.id == invoice_id,
            ApVendorInvoice.tenant_id == tenant_id,
        )
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="供应商发票不存在")

    po_id = purchase_order_id or invoice.purchase_order_id
    if not po_id:
        raise HTTPException(status_code=422, detail="必须指定采购订单才能三单匹配")

    po = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.id == po_id, PurchaseOrder.tenant_id == tenant_id)
        .first()
    )
    if not po:
        raise HTTPException(status_code=404, detail="采购订单不存在")

    invoice.status = INVOICE_STATUS_PENDING_MATCH
    cfg = config_service.get_or_create_config(db, tenant_id)
    receipt_map = _receipt_qty_by_material(db, tenant_id, po.id)
    snapshots = _build_line_snapshots(_po_lines(db, po.id), invoice, receipt_map)
    result = evaluate_three_way_match(
        po_supplier_id=po.supplier_id,
        invoice_supplier_id=invoice.supplier_id,
        po_amount=Decimal(str(po.amount_with_tax or po.total_amount or 0)),
        invoice_amount=Decimal(str(invoice.amount_total or 0)),
        lines=snapshots,
        tolerance_pct=Decimal(str(cfg.amount_tolerance_pct)),
        qty_tolerance=Decimal(str(cfg.qty_tolerance or 0)),
        block_without_receipt=bool(cfg.block_without_receipt),
        is_prepayment=bool(invoice.is_prepayment),
        prepayment_special_approved=_has_prepay_approval(db, tenant_id, invoice.id),
    )

    match = ApMatchRecord(
        tenant_id=tenant_id,
        match_no=next_no(db, ApMatchRecord, tenant_id, "ATM", "match_no"),
        purchase_order_id=po.id,
        invoice_id=invoice.id,
        supplier_id=invoice.supplier_id,
        status=MATCH_PENDING,
        po_amount=result.po_amount,
        receipt_qty=result.receipt_qty,
        invoice_qty=result.invoice_qty,
        invoice_amount=result.invoice_amount,
        qty_variance=result.qty_variance,
        amount_variance=result.amount_variance,
        amount_variance_pct=result.amount_variance_pct,
        tolerance_pct=result.tolerance_pct,
        block_reasons=json.dumps(result.reasons, ensure_ascii=False),
        matched_at=_utc_now(),
        matched_by=user.id,
        created_by=user.id,
    )
    if result.blocked:
        match.status = MATCH_MISMATCH_BLOCKED
        invoice.status = INVOICE_STATUS_MISMATCH_BLOCKED
    else:
        match.status = MATCH_MATCHED
        invoice.status = INVOICE_STATUS_MATCHED

    db.add(match)
    db.flush()
    _persist_variances(db, tenant_id, match.id, result.variances)
    db.commit()
    return get_match(db, tenant_id, match.id)


def get_match(db: Session, tenant_id: int, match_id: int) -> ApMatchRecord:
    row = (
        db.query(ApMatchRecord)
        .options(joinedload(ApMatchRecord.variances))
        .filter(ApMatchRecord.id == match_id, ApMatchRecord.tenant_id == tenant_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="匹配记录不存在")
    return row


def list_matches(
    db: Session,
    tenant_id: int,
    *,
    status_filter: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Tuple[List[ApMatchRecord], int]:
    q = db.query(ApMatchRecord).filter(ApMatchRecord.tenant_id == tenant_id)
    if status_filter:
        q = q.filter(ApMatchRecord.status == status_filter)
    total = q.count()
    items = (
        q.options(joinedload(ApMatchRecord.variances))
        .order_by(ApMatchRecord.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total
