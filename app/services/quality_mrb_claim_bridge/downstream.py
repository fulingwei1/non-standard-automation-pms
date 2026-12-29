# -*- coding: utf-8 -*-
"""MRB 处置下游单据联动。"""

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import (
    QualityCostEntry,
    QualityDownstreamDoc,
    QualityIsolationLot,
    QualityNcr,
)
from app.services.quality_mrb_claim_bridge import codes, constants as C
from app.services.quality_mrb_claim_bridge.money import hours, money, qty
from app.services.quality_mrb_claim_bridge.tenant import next_seq


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _add_doc(
    db: Session,
    tid: int,
    ncr: QualityNcr,
    mrb_id: int,
    doc_type: str,
    prefix: str,
    *,
    amount=0,
    purchase_request_id=None,
    rework_order_id=None,
    payload: Optional[dict] = None,
) -> QualityDownstreamDoc:
    existing = (
        db.query(QualityDownstreamDoc)
        .filter_by(tenant_id=tid, mrb_decision_id=mrb_id, doc_type=doc_type)
        .first()
    )
    if existing:
        return existing
    doc = QualityDownstreamDoc(
        tenant_id=tid,
        doc_no=codes.doc_no(prefix, next_seq(db, QualityDownstreamDoc, tid)),
        doc_type=doc_type,
        ncr_id=ncr.id,
        mrb_decision_id=mrb_id,
        project_id=ncr.project_id,
        purchase_order_id=ncr.purchase_order_id,
        purchase_request_id=purchase_request_id,
        rework_order_id=rework_order_id,
        qty=qty(ncr.defect_qty),
        amount=money(amount),
        status="OPEN",
        payload_json=json.dumps(payload or {}, ensure_ascii=False),
    )
    db.add(doc)
    db.flush()
    return doc


def _add_cost(
    db: Session,
    tid: int,
    ncr: QualityNcr,
    category: str,
    amount,
    *,
    labor_hours=0,
    source_doc_type: str = None,
    source_doc_id: int = None,
    remark: str = None,
    user_id: int = None,
) -> QualityCostEntry:
    existing = (
        db.query(QualityCostEntry)
        .filter_by(
            tenant_id=tid,
            ncr_id=ncr.id,
            cost_category=category,
            source_doc_type=source_doc_type,
            source_doc_id=source_doc_id,
        )
        .first()
    )
    if existing:
        return existing
    entry = QualityCostEntry(
        tenant_id=tid,
        entry_no=codes.cost_no(next_seq(db, QualityCostEntry, tid)),
        ncr_id=ncr.id,
        project_id=ncr.project_id,
        cost_category=category,
        amount=money(amount),
        labor_hours=hours(labor_hours),
        source_doc_type=source_doc_type,
        source_doc_id=source_doc_id,
        remark=remark,
        created_by=user_id,
    )
    db.add(entry)
    db.flush()
    return entry


def _create_urgent_purchase(db: Session, tid: int, ncr: QualityNcr, user_id: int) -> Optional[int]:
    """创建紧急补采申请（关联原项目与原采购单语义）。"""
    try:
        from app.models.purchase import PurchaseRequest, PurchaseRequestItem
        from app.models.material import Material
    except Exception:
        return None

    material_code = "UNKNOWN"
    material_name = "不合格补料"
    unit = "件"
    unit_price = money(0)
    if ncr.material_id:
        mat = db.query(Material).filter(Material.id == ncr.material_id).first()
        if mat:
            material_code = getattr(mat, "material_code", None) or material_code
            material_name = getattr(mat, "material_name", None) or material_name
            unit = getattr(mat, "unit", None) or unit
            unit_price = money(getattr(mat, "standard_price", 0) or 0)

    pr = PurchaseRequest(
        tenant_id=tid,
        request_no=codes.urgent_pr_no(next_seq(db, PurchaseRequest, tid)),
        project_id=ncr.project_id,
        supplier_id=ncr.vendor_id,
        request_type="URGENT",
        source_type="QUALITY_NCR",
        source_id=ncr.id,
        request_reason=f"MRB退货换货紧急补采，关联NCR={ncr.ncr_no}, PO={ncr.purchase_order_id}",
        required_date=date.today(),
        total_amount=money(unit_price * qty(ncr.defect_qty)),
        status="DRAFT",
        requested_by=user_id,
        requested_at=_utcnow(),
        remark=f"origin_po={ncr.purchase_order_id}",
    )
    db.add(pr)
    db.flush()
    item = PurchaseRequestItem(
        tenant_id=tid,
        request_id=pr.id,
        material_id=ncr.material_id,
        material_code=material_code,
        material_name=material_name,
        unit=unit,
        quantity=qty(ncr.defect_qty),
        unit_price=unit_price,
        amount=money(unit_price * qty(ncr.defect_qty)),
        required_date=date.today(),
    )
    db.add(item)
    db.flush()
    return pr.id


def release_isolation(db: Session, lot: QualityIsolationLot, user_id: int) -> None:
    lot.status = C.LOT_RELEASED
    lot.locked = False
    lot.released_at = _utcnow()
    lot.released_by = user_id
    if lot.batch_no:
        try:
            from app.models.production.material_tracking import MaterialBatch

            q = db.query(MaterialBatch).filter(MaterialBatch.batch_no == lot.batch_no)
            if hasattr(MaterialBatch, "tenant_id"):
                q = q.filter(MaterialBatch.tenant_id == lot.tenant_id)
            for batch in q.all():
                batch.status = "ACTIVE"
                batch.quality_status = "CONCESSION"
        except Exception:
            pass


def consume_isolation(db: Session, lot: QualityIsolationLot) -> None:
    lot.status = C.LOT_CONSUMED
    lot.locked = True


def handle_return_replace(
    db: Session, tid: int, ncr: QualityNcr, mrb_id: int, lot: QualityIsolationLot, user_id: int
) -> List[QualityDownstreamDoc]:
    consume_isolation(db, lot)
    ret = _add_doc(
        db,
        tid,
        ncr,
        mrb_id,
        C.DOC_RETURN,
        "RTN",
        payload={"vendor_id": ncr.vendor_id, "purchase_order_id": ncr.purchase_order_id},
    )
    pr_id = _create_urgent_purchase(db, tid, ncr, user_id)
    urgent = _add_doc(
        db,
        tid,
        ncr,
        mrb_id,
        C.DOC_URGENT,
        "UPR",
        purchase_request_id=pr_id,
        payload={"purchase_request_id": pr_id},
    )
    return [ret, urgent]


def handle_rework(
    db: Session,
    tid: int,
    ncr: QualityNcr,
    mrb_id: int,
    lot: QualityIsolationLot,
    user_id: int,
    *,
    rework_hours=0,
    material_cost=0,
    labor_rate=0,
) -> Dict[str, Any]:
    consume_isolation(db, lot)
    # 先乘后四舍五入，避免费率中间舍入放大误差
    labor_cost = money(Decimal(str(rework_hours or 0)) * Decimal(str(labor_rate or 0)))
    mat_cost = money(material_cost)
    doc = _add_doc(
        db,
        tid,
        ncr,
        mrb_id,
        C.DOC_REWORK,
        "RWK",
        amount=money(labor_cost + mat_cost),
        payload={
            "rework_hours": str(hours(rework_hours)),
            "material_cost": str(mat_cost),
            "labor_cost": str(labor_cost),
        },
    )
    labor_entry = _add_cost(
        db,
        tid,
        ncr,
        C.COQ_REWORK_LABOR,
        labor_cost,
        labor_hours=rework_hours,
        source_doc_type=C.DOC_REWORK,
        source_doc_id=doc.id,
        remark="厂内返工工时",
        user_id=user_id,
    )
    mat_entry = None
    if mat_cost > 0:
        mat_entry = _add_cost(
            db,
            tid,
            ncr,
            C.COQ_REWORK_MATERIAL,
            mat_cost,
            source_doc_type=C.DOC_REWORK,
            source_doc_id=doc.id,
            remark="返工辅料",
            user_id=user_id,
        )
    return {"docs": [doc], "costs": [c for c in [labor_entry, mat_entry] if c]}


def handle_concession(
    db: Session, lot: QualityIsolationLot, user_id: int
) -> None:
    release_isolation(db, lot, user_id)


def handle_scrap(
    db: Session,
    tid: int,
    ncr: QualityNcr,
    mrb_id: int,
    lot: QualityIsolationLot,
    user_id: int,
    *,
    scrap_amount=0,
) -> Dict[str, Any]:
    consume_isolation(db, lot)
    amount = money(scrap_amount)
    doc = _add_doc(db, tid, ncr, mrb_id, C.DOC_SCRAP, "SCP", amount=amount)
    cost = _add_cost(
        db,
        tid,
        ncr,
        C.COQ_SCRAP,
        amount,
        source_doc_type=C.DOC_SCRAP,
        source_doc_id=doc.id,
        remark="报废质量损失",
        user_id=user_id,
    )
    return {"docs": [doc], "costs": [cost]}
