# -*- coding: utf-8 -*-
"""MRB 评审决议与下游联动。"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import (
    QualityDownstreamDoc,
    QualityIsolationLot,
    QualityMrbDecision,
    QualityNcr,
)
from app.models.user import User
from app.services.quality_mrb_claim_bridge import codes, constants as C
from app.services.quality_mrb_claim_bridge import downstream as ds
from app.services.quality_mrb_claim_bridge.serialize import (
    cost_dict,
    doc_dict,
    lot_dict,
    mrb_dict,
    ncr_dict,
)
from app.services.quality_mrb_claim_bridge.tenant import next_seq, require_tenant


def _load_ncr(db: Session, tid: int, ncr_id: int) -> QualityNcr:
    ncr = db.query(QualityNcr).filter_by(id=ncr_id, tenant_id=tid).first()
    if not ncr:
        raise HTTPException(404, "NCR 不存在或不属于当前租户")
    return ncr


def _validate_concession(disposition: str, risk_assessment: str, approver_sign: str, approver_id):
    if disposition != C.DISP_CONCESSION:
        return
    if not (risk_assessment or "").strip():
        raise HTTPException(422, "让步接收必须填写工程风险评估")
    if not (approver_sign or "").strip() or not approver_id:
        raise HTTPException(422, "让步接收必须填写审批人签字留痕")


def submit_mrb_decision(
    db: Session,
    user: User,
    ncr_id: int,
    disposition: str,
    *,
    quality_vote: Optional[str] = None,
    engineering_vote: Optional[str] = None,
    purchasing_vote: Optional[str] = None,
    production_vote: Optional[str] = None,
    risk_assessment: Optional[str] = None,
    approver_id: Optional[int] = None,
    approver_sign: Optional[str] = None,
    remark: Optional[str] = None,
    rework_hours=0,
    material_cost=0,
    labor_rate=0,
    scrap_amount=0,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """跨部门 MRB 决议并自动触发下游闭环。"""
    tid = require_tenant(user)
    disposition = (disposition or "").upper()
    if disposition not in C.DISPOSITIONS:
        raise HTTPException(422, f"不支持的处置类型: {disposition}")
    _validate_concession(disposition, risk_assessment or "", approver_sign or "", approver_id)

    if request_id:
        prior = (
            db.query(QualityMrbDecision)
            .filter_by(tenant_id=tid, request_id=request_id)
            .first()
        )
        if prior:
            return _pack_decision(db, tid, prior, replayed=True)

    ncr = _load_ncr(db, tid, ncr_id)
    existing = db.query(QualityMrbDecision).filter_by(tenant_id=tid, ncr_id=ncr.id).first()
    if existing:
        return _pack_decision(db, tid, existing, replayed=True)

    lot = (
        db.query(QualityIsolationLot)
        .filter_by(tenant_id=tid, ncr_id=ncr.id)
        .first()
    )
    if not lot:
        raise HTTPException(409, "NCR 缺少隔离批次，无法决议")

    decision = QualityMrbDecision(
        tenant_id=tid,
        decision_no=codes.mrb_no(next_seq(db, QualityMrbDecision, tid)),
        ncr_id=ncr.id,
        isolation_lot_id=lot.id,
        disposition=disposition,
        quality_vote=quality_vote,
        engineering_vote=engineering_vote,
        purchasing_vote=purchasing_vote,
        production_vote=production_vote,
        risk_assessment=risk_assessment,
        approver_id=approver_id,
        approver_sign=approver_sign,
        decided_by=user.id,
        decided_at=datetime.now(timezone.utc).replace(tzinfo=None),
        remark=remark,
        request_id=request_id,
    )
    db.add(decision)
    db.flush()

    docs = []
    costs = []
    if disposition == C.DISP_RETURN:
        docs = ds.handle_return_replace(db, tid, ncr, decision.id, lot, user.id)
    elif disposition == C.DISP_REWORK:
        result = ds.handle_rework(
            db,
            tid,
            ncr,
            decision.id,
            lot,
            user.id,
            rework_hours=rework_hours,
            material_cost=material_cost,
            labor_rate=labor_rate,
        )
        docs = result["docs"]
        costs = result["costs"]
    elif disposition == C.DISP_CONCESSION:
        ds.handle_concession(db, lot, user.id)
    elif disposition == C.DISP_SCRAP:
        result = ds.handle_scrap(
            db, tid, ncr, decision.id, lot, user.id, scrap_amount=scrap_amount
        )
        docs = result["docs"]
        costs = result["costs"]

    ncr.status = C.NCR_DECIDED
    db.commit()
    db.refresh(decision)
    db.refresh(ncr)
    db.refresh(lot)
    return {
        "replayed": False,
        "ncr": ncr_dict(ncr),
        "isolation": lot_dict(lot),
        "decision": mrb_dict(decision),
        "downstream_docs": [doc_dict(d) for d in docs],
        "cost_entries": [cost_dict(c) for c in costs],
    }


def _pack_decision(db: Session, tid: int, decision: QualityMrbDecision, replayed: bool):
    ncr = db.query(QualityNcr).filter_by(id=decision.ncr_id, tenant_id=tid).first()
    lot = (
        db.query(QualityIsolationLot)
        .filter_by(tenant_id=tid, ncr_id=decision.ncr_id)
        .first()
    )
    docs = (
        db.query(QualityDownstreamDoc)
        .filter_by(tenant_id=tid, mrb_decision_id=decision.id)
        .all()
    )
    return {
        "replayed": replayed,
        "ncr": ncr_dict(ncr) if ncr else None,
        "isolation": lot_dict(lot) if lot else None,
        "decision": mrb_dict(decision),
        "downstream_docs": [doc_dict(d) for d in docs],
        "cost_entries": [],
    }
