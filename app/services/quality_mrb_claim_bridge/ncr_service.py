# -*- coding: utf-8 -*-
"""质检不合格 → NCR + 隔离区锁定。"""

import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.production.quality_inspection import QualityInspection
from app.models.quality_mrb_claim_bridge import QualityIsolationLot, QualityNcr
from app.models.user import User
from app.services.quality_mrb_claim_bridge import codes, constants as C
from app.services.quality_mrb_claim_bridge.money import qty
from app.services.quality_mrb_claim_bridge.serialize import lot_dict, ncr_dict
from app.services.quality_mrb_claim_bridge.tenant import next_seq, require_tenant


def _normalize_source(inspection_type: str) -> str:
    raw = (inspection_type or "").upper()
    if raw in {C.IQC, "INCOMING"}:
        return C.IQC
    if raw in {C.IPQC, "PROCESS"}:
        return C.IPQC
    raise HTTPException(422, f"仅支持 IQC/IPQC 不合格联动，当前类型: {inspection_type}")


def _load_inspection(db: Session, inspection_id: int) -> QualityInspection:
    row = db.query(QualityInspection).filter(QualityInspection.id == inspection_id).first()
    if not row:
        raise HTTPException(404, "质检记录不存在")
    return row


def _lock_material_batch(db: Session, tenant_id: int, batch_no: Optional[str], material_id):
    """尽量将生产批次标记为 LOCKED（表不存在时跳过）。"""
    if not batch_no:
        return
    try:
        from app.models.production.material_tracking import MaterialBatch
    except Exception:
        return
    q = db.query(MaterialBatch).filter(MaterialBatch.batch_no == batch_no)
    if hasattr(MaterialBatch, "tenant_id"):
        q = q.filter(MaterialBatch.tenant_id == tenant_id)
    if material_id is not None:
        q = q.filter(MaterialBatch.material_id == material_id)
    for batch in q.all():
        batch.status = "LOCKED"
        batch.quality_status = "ISOLATED"


def sync_fail_inspection_to_ncr(
    db: Session,
    user: User,
    inspection_id: int,
    *,
    project_id: Optional[int] = None,
    purchase_order_id: Optional[int] = None,
    vendor_id: Optional[int] = None,
    evidence_links: Optional[List[str]] = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """IQC/IPQC 判定不合格时生成 NCR 并转入隔离区。"""
    tid = require_tenant(user)
    inspection = _load_inspection(db, inspection_id)
    if (inspection.inspection_result or "").upper() != "FAIL":
        raise HTTPException(422, "仅不合格(FAIL)质检可生成 NCR 并隔离")

    source = _normalize_source(inspection.inspection_type)
    if request_id:
        prior = (
            db.query(QualityNcr)
            .filter_by(tenant_id=tid, request_id=request_id)
            .first()
        )
        if prior:
            lot = db.query(QualityIsolationLot).filter_by(tenant_id=tid, ncr_id=prior.id).first()
            return {"replayed": True, "ncr": ncr_dict(prior), "isolation": lot_dict(lot) if lot else None}

    existing = (
        db.query(QualityNcr)
        .filter_by(tenant_id=tid, source_inspection_id=inspection_id)
        .first()
    )
    if existing:
        lot = db.query(QualityIsolationLot).filter_by(tenant_id=tid, ncr_id=existing.id).first()
        return {"replayed": True, "ncr": ncr_dict(existing), "isolation": lot_dict(lot) if lot else None}

    defect_qty = qty(inspection.defect_qty or inspection.inspection_qty or 0)
    if defect_qty <= 0:
        raise HTTPException(422, "不合格数量必须大于 0")

    ncr = QualityNcr(
        tenant_id=tid,
        ncr_no=codes.ncr_no(next_seq(db, QualityNcr, tid)),
        source_type=source,
        source_inspection_id=inspection_id,
        material_id=inspection.material_id,
        batch_no=inspection.batch_no,
        project_id=project_id,
        purchase_order_id=purchase_order_id,
        vendor_id=vendor_id,
        defect_qty=defect_qty,
        defect_type=inspection.defect_type,
        defect_description=inspection.defect_description,
        evidence_links=json.dumps(evidence_links or [], ensure_ascii=False),
        status=C.NCR_MRB_PENDING,
        created_by=user.id,
        request_id=request_id,
    )
    db.add(ncr)
    db.flush()

    lot = QualityIsolationLot(
        tenant_id=tid,
        lot_no=codes.lot_no(next_seq(db, QualityIsolationLot, tid)),
        ncr_id=ncr.id,
        material_id=inspection.material_id,
        batch_no=inspection.batch_no,
        qty=defect_qty,
        status=C.LOT_ISOLATED,
        location_code="Q-HOLD",
        locked=True,
    )
    db.add(lot)
    _lock_material_batch(db, tid, inspection.batch_no, inspection.material_id)
    db.commit()
    db.refresh(ncr)
    db.refresh(lot)
    return {"replayed": False, "ncr": ncr_dict(ncr), "isolation": lot_dict(lot)}


def list_isolation_queue(
    db: Session,
    user: User,
    *,
    status: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    tid = require_tenant(user)
    q = db.query(QualityIsolationLot).filter(QualityIsolationLot.tenant_id == tid)
    if status:
        q = q.filter(QualityIsolationLot.status == status)
    else:
        q = q.filter(QualityIsolationLot.status == C.LOT_ISOLATED)
    total = q.count()
    rows = q.order_by(QualityIsolationLot.id.desc()).offset(offset).limit(limit).all()
    items = []
    for lot in rows:
        ncr = db.query(QualityNcr).filter_by(id=lot.ncr_id, tenant_id=tid).first()
        items.append({"isolation": lot_dict(lot), "ncr": ncr_dict(ncr) if ncr else None})
    return {"items": items, "total": total}
