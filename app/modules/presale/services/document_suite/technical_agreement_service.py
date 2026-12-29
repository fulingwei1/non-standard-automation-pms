# -*- coding: utf-8 -*-
"""技术协议自动拟定、编辑与版本流转。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.sales.leads import Opportunity, OpportunityRequirement
from app.models.sales.technical_assessment import RequirementFreeze
from app.modules.presale.models.core import PresaleSupportTicket
from app.modules.presale.models.document_suite import PresaleTechnicalAgreement
from app.modules.presale.models.lifecycle import PresaleFlow
from app.modules.presale.services.document_suite.content_builder import (
    build_technical_agreement_content,
)
from app.modules.presale.services.document_suite.hashing import (
    build_agreement_source_snapshot,
    build_proposal_snapshot,
    build_requirement_snapshot,
    stable_hash,
)
from app.modules.presale.services.document_suite.serializers import (
    serialize_technical_agreement,
)


EDITABLE_STATUSES = {"DRAFT", "IN_REVIEW", "OUT_OF_SYNC"}
LOCKED_STATUSES = {"FINALIZED", "SUPERSEDED"}


def _require_tenant(user) -> int:
    if user.tenant_id is None and not getattr(user, "is_superuser", False):
        raise HTTPException(403, "当前用户未关联租户")
    if user.tenant_id is None:
        raise HTTPException(400, "超级用户操作需指定租户上下文")
    return int(user.tenant_id)


def _opportunity(db: Session, tenant_id: int, opportunity_id: int) -> Opportunity:
    opp = (
        db.query(Opportunity)
        .filter(Opportunity.id == opportunity_id, Opportunity.tenant_id == tenant_id)
        .first()
    )
    if not opp:
        raise HTTPException(404, "商机不存在或不属于当前租户")
    return opp


def _latest_freeze(
    db: Session, tenant_id: int, opportunity_id: int
) -> Optional[RequirementFreeze]:
    return (
        db.query(RequirementFreeze)
        .filter(
            RequirementFreeze.tenant_id == tenant_id,
            RequirementFreeze.source_type == "OPPORTUNITY",
            RequirementFreeze.source_id == opportunity_id,
        )
        .order_by(RequirementFreeze.version_number.desc(), RequirementFreeze.id.desc())
        .first()
    )


def _ticket_and_flow(
    db: Session, tenant_id: int, opportunity_id: int
) -> Tuple[Optional[PresaleSupportTicket], Optional[PresaleFlow]]:
    ticket = (
        db.query(PresaleSupportTicket)
        .filter(
            PresaleSupportTicket.opportunity_id == opportunity_id,
            PresaleSupportTicket.tenant_id == tenant_id,
        )
        .order_by(PresaleSupportTicket.id.desc())
        .first()
    )
    if not ticket:
        return None, None
    flow = (
        db.query(PresaleFlow)
        .filter(PresaleFlow.ticket_id == ticket.id, PresaleFlow.tenant_id == tenant_id)
        .first()
    )
    return ticket, flow


def _requirements_payload(
    db: Session, tenant_id: int, opportunity_id: int
) -> List[Dict[str, Any]]:
    rows = (
        db.query(OpportunityRequirement)
        .filter(
            OpportunityRequirement.opportunity_id == opportunity_id,
            OpportunityRequirement.tenant_id == tenant_id,
        )
        .all()
    )
    return [
        {
            "id": r.id,
            "product_object": getattr(r, "product_object", None),
            "ct_seconds": getattr(r, "ct_seconds", None),
            "acceptance_criteria": getattr(r, "acceptance_criteria", None),
            "interface_desc": getattr(r, "interface_desc", None),
        }
        for r in rows
    ]


def _next_version(db: Session, tenant_id: int, opportunity_id: int) -> int:
    current = (
        db.query(PresaleTechnicalAgreement.version_no)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .first()
    )
    return int(current[0]) + 1 if current else 1


def _supersede_active_drafts(db: Session, tenant_id: int, opportunity_id: int) -> None:
    rows = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
            PresaleTechnicalAgreement.status.in_(["DRAFT", "IN_REVIEW", "OUT_OF_SYNC"]),
        )
        .all()
    )
    for row in rows:
        row.status = "SUPERSEDED"
        row.is_active = False


def collect_agreement_upstream(
    db: Session, tenant_id: int, opportunity_id: int
) -> Dict[str, Any]:
    """收集技术协议上游快照（需求冻结 + 方案）。"""
    opp = _opportunity(db, tenant_id, opportunity_id)
    freeze = _latest_freeze(db, tenant_id, opportunity_id)
    ticket, flow = _ticket_and_flow(db, tenant_id, opportunity_id)
    requirements = _requirements_payload(db, tenant_id, opportunity_id)
    plan = (flow.data or {}).get("plan") if flow else {}
    proposal_id = flow.solution_id if flow else None
    solution_version = str(flow.revision) if flow else None
    req_snap = build_requirement_snapshot(
        freeze_id=freeze.id if freeze else None,
        freeze_version=freeze.version_number if freeze else None,
        freeze_type=freeze.freeze_type if freeze else None,
        requirements=requirements,
    )
    prop_snap = build_proposal_snapshot(
        proposal_id=proposal_id,
        solution_version=solution_version,
        flow_revision=flow.revision if flow else None,
        plan=plan or {},
    )
    source = build_agreement_source_snapshot(req_snap, prop_snap)
    return {
        "opportunity": opp,
        "freeze": freeze,
        "ticket": ticket,
        "flow": flow,
        "requirements": requirements,
        "plan": plan or {},
        "source_snapshot": source,
        "source_hash": stable_hash(source),
        "proposal_id": proposal_id,
        "solution_version": solution_version,
    }


def generate_technical_agreement(
    db: Session,
    user,
    *,
    opportunity_id: int,
    force_new: bool = False,
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    upstream = collect_agreement_upstream(db, tenant_id, opportunity_id)
    opp = upstream["opportunity"]

    if not force_new:
        existing = (
            db.query(PresaleTechnicalAgreement)
            .filter(
                PresaleTechnicalAgreement.tenant_id == tenant_id,
                PresaleTechnicalAgreement.opportunity_id == opportunity_id,
                PresaleTechnicalAgreement.is_active.is_(True),
                PresaleTechnicalAgreement.source_hash == upstream["source_hash"],
                PresaleTechnicalAgreement.status.in_(["DRAFT", "IN_REVIEW", "FINALIZED"]),
            )
            .order_by(PresaleTechnicalAgreement.version_no.desc())
            .first()
        )
        if existing:
            return serialize_technical_agreement(existing)

    _supersede_active_drafts(db, tenant_id, opportunity_id)
    content = build_technical_agreement_content(
        customer_name="",
        opportunity_name=getattr(opp, "opp_name", None) or "",
        plan=upstream["plan"],
        requirements=upstream["requirements"],
    )
    freeze = upstream["freeze"]
    ticket = upstream["ticket"]
    flow = upstream["flow"]
    version_no = _next_version(db, tenant_id, opportunity_id)
    row = PresaleTechnicalAgreement(
        tenant_id=tenant_id,
        opportunity_id=opportunity_id,
        ticket_id=ticket.id if ticket else None,
        flow_id=flow.id if flow else None,
        requirement_freeze_id=freeze.id if freeze else None,
        proposal_id=upstream["proposal_id"],
        solution_version=upstream["solution_version"],
        version_no=version_no,
        status="DRAFT",
        title=f"技术协议-{getattr(opp, 'opp_code', None) or opportunity_id}-V{version_no}",
        content=content,
        source_snapshot=upstream["source_snapshot"],
        source_hash=upstream["source_hash"],
        sync_status="IN_SYNC",
        created_by=user.id,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_technical_agreement(row)


def list_technical_agreements(
    db: Session, user, *, opportunity_id: int
) -> List[Dict[str, Any]]:
    tenant_id = _require_tenant(user)
    _opportunity(db, tenant_id, opportunity_id)
    rows = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .all()
    )
    return [serialize_technical_agreement(r) for r in rows]


def get_technical_agreement(db: Session, user, agreement_id: int) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.id == agreement_id,
            PresaleTechnicalAgreement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "技术协议不存在")
    return serialize_technical_agreement(row)


def _load_editable(db: Session, tenant_id: int, agreement_id: int) -> PresaleTechnicalAgreement:
    row = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.id == agreement_id,
            PresaleTechnicalAgreement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "技术协议不存在")
    if row.status in LOCKED_STATUSES and row.status != "OUT_OF_SYNC":
        if row.status == "FINALIZED":
            raise HTTPException(400, "已定稿技术协议不可直接编辑，请重新拟定新版本")
        raise HTTPException(400, f"当前状态 {row.status} 不可编辑")
    if row.status not in EDITABLE_STATUSES:
        raise HTTPException(400, f"当前状态 {row.status} 不可编辑")
    return row


def update_technical_agreement_content(
    db: Session, user, agreement_id: int, content: Dict[str, Any]
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = _load_editable(db, tenant_id, agreement_id)
    row.content = content
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_technical_agreement(row)


def submit_technical_agreement_review(
    db: Session, user, agreement_id: int
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = _load_editable(db, tenant_id, agreement_id)
    if row.status not in {"DRAFT", "OUT_OF_SYNC"}:
        raise HTTPException(400, "仅草稿或失步状态可提交评审")
    row.status = "IN_REVIEW"
    row.sync_status = "IN_SYNC"
    row.out_of_sync_reasons = []
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_technical_agreement(row)


def finalize_technical_agreement(
    db: Session, user, agreement_id: int
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.id == agreement_id,
            PresaleTechnicalAgreement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "技术协议不存在")
    if row.status not in {"DRAFT", "IN_REVIEW"}:
        raise HTTPException(400, "仅草稿或评审中可定稿")
    # 同商机其他活跃版本标记为被替代（保留 FINALIZED 历史）
    others = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == row.opportunity_id,
            PresaleTechnicalAgreement.id != row.id,
            PresaleTechnicalAgreement.is_active.is_(True),
            PresaleTechnicalAgreement.status.in_(["DRAFT", "IN_REVIEW", "OUT_OF_SYNC"]),
        )
        .all()
    )
    for other in others:
        other.status = "SUPERSEDED"
        other.is_active = False
    row.status = "FINALIZED"
    row.sync_status = "IN_SYNC"
    row.out_of_sync_reasons = []
    row.finalized_by = user.id
    row.finalized_at = datetime.utcnow()
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_technical_agreement(row)
