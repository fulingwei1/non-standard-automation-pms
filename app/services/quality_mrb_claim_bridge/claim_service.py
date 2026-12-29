# -*- coding: utf-8 -*-
"""供应商质量索赔/扣款。"""

import csv
import json
from io import StringIO
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import (
    QualityMrbDecision,
    QualityNcr,
    SupplierQualityClaim,
)
from app.models.user import User
from app.services.quality_mrb_claim_bridge import codes, constants as C
from app.services.quality_mrb_claim_bridge.money import money
from app.services.quality_mrb_claim_bridge.serialize import claim_dict
from app.services.quality_mrb_claim_bridge.tenant import next_seq, require_tenant

CLAIM_TYPES = {C.CLAIM_RETURN, C.CLAIM_REWORK, C.CLAIM_FREIGHT, C.CLAIM_SCRAP}


def create_supplier_claim(
    db: Session,
    user: User,
    ncr_id: int,
    claim_type: str,
    amount,
    *,
    evidence_links: Optional[List[str]] = None,
    remark: Optional[str] = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """一键生成供应商质量索赔/扣款单。"""
    tid = require_tenant(user)
    claim_type = (claim_type or "").upper()
    if claim_type not in CLAIM_TYPES:
        raise HTTPException(422, f"不支持的索赔类型: {claim_type}")

    amount = money(amount)
    if amount <= 0:
        raise HTTPException(422, "索赔金额必须大于 0")

    if request_id:
        prior = (
            db.query(SupplierQualityClaim)
            .filter_by(tenant_id=tid, request_id=request_id)
            .first()
        )
        if prior:
            return {"replayed": True, "claim": claim_dict(prior)}

    ncr = db.query(QualityNcr).filter_by(id=ncr_id, tenant_id=tid).first()
    if not ncr:
        raise HTTPException(404, "NCR 不存在或不属于当前租户")
    if not ncr.vendor_id:
        raise HTTPException(422, "NCR 未关联供应商，无法生成索赔单")

    existing = (
        db.query(SupplierQualityClaim)
        .filter_by(tenant_id=tid, ncr_id=ncr.id, claim_type=claim_type)
        .first()
    )
    if existing:
        return {"replayed": True, "claim": claim_dict(existing)}

    mrb = db.query(QualityMrbDecision).filter_by(tenant_id=tid, ncr_id=ncr.id).first()
    claim = SupplierQualityClaim(
        tenant_id=tid,
        claim_no=codes.claim_no(next_seq(db, SupplierQualityClaim, tid)),
        ncr_id=ncr.id,
        mrb_decision_id=mrb.id if mrb else None,
        vendor_id=ncr.vendor_id,
        project_id=ncr.project_id,
        claim_type=claim_type,
        amount=amount,
        evidence_links=json.dumps(evidence_links or [], ensure_ascii=False),
        vendor_confirm_status=C.VENDOR_PENDING,
        settlement_deducted=False,
        status="OPEN",
        created_by=user.id,
        request_id=request_id,
        remark=remark,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return {"replayed": False, "claim": claim_dict(claim)}


def list_claims(
    db: Session,
    user: User,
    *,
    vendor_id: Optional[int] = None,
    status: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    tid = require_tenant(user)
    q = db.query(SupplierQualityClaim).filter(SupplierQualityClaim.tenant_id == tid)
    if vendor_id is not None:
        q = q.filter(SupplierQualityClaim.vendor_id == vendor_id)
    if status:
        q = q.filter(SupplierQualityClaim.status == status)
    total = q.count()
    rows = q.order_by(SupplierQualityClaim.id.desc()).offset(offset).limit(limit).all()
    return {"items": [claim_dict(r) for r in rows], "total": total}


def mark_settlement_deducted(db: Session, user: User, claim_id: int, deducted: bool = True):
    tid = require_tenant(user)
    claim = db.query(SupplierQualityClaim).filter_by(id=claim_id, tenant_id=tid).first()
    if not claim:
        raise HTTPException(404, "索赔单不存在")
    claim.settlement_deducted = bool(deducted)
    db.commit()
    db.refresh(claim)
    return claim_dict(claim)


def update_vendor_confirm(db: Session, user: User, claim_id: int, status: str):
    tid = require_tenant(user)
    status = (status or "").upper()
    if status not in {C.VENDOR_PENDING, C.VENDOR_CONFIRMED, C.VENDOR_DISPUTED}:
        raise HTTPException(422, "无效的供应商确认状态")
    claim = db.query(SupplierQualityClaim).filter_by(id=claim_id, tenant_id=tid).first()
    if not claim:
        raise HTTPException(404, "索赔单不存在")
    claim.vendor_confirm_status = status
    db.commit()
    db.refresh(claim)
    return claim_dict(claim)


def export_claims_csv(db: Session, user: User) -> str:
    tid = require_tenant(user)
    rows = (
        db.query(SupplierQualityClaim)
        .filter(SupplierQualityClaim.tenant_id == tid)
        .order_by(SupplierQualityClaim.id.asc())
        .all()
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "claim_no",
            "ncr_id",
            "vendor_id",
            "project_id",
            "claim_type",
            "amount",
            "vendor_confirm_status",
            "settlement_deducted",
            "status",
            "evidence_links",
            "remark",
        ]
    )
    for r in rows:
        amount = money(r.amount)
        writer.writerow(
            [
                r.claim_no,
                r.ncr_id,
                r.vendor_id,
                r.project_id or "",
                r.claim_type,
                f"{amount:.2f}",
                r.vendor_confirm_status,
                "Y" if r.settlement_deducted else "N",
                r.status,
                r.evidence_links or "",
                r.remark or "",
            ]
        )
    return buf.getvalue()
