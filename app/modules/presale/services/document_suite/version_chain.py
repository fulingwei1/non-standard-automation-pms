# -*- coding: utf-8 -*-
"""售前五件套同源版本链：状态汇总、失步检测、一键重拟。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.sales.leads import Opportunity
from app.models.sales.quotes import Quote
from app.models.sales.technical_assessment import RequirementFreeze
from app.modules.presale.models.core import PresaleSupportTicket
from app.modules.presale.models.document_suite import (
    PresaleContractDraft,
    PresaleTechnicalAgreement,
)
from app.modules.presale.models.lifecycle import PresaleFlow
from app.modules.presale.services.document_suite.contract_draft_service import (
    generate_contract_draft,
)
from app.modules.presale.services.document_suite.hashing import (
    build_contract_source_snapshot,
    build_quote_snapshot,
    stable_hash,
)
from app.modules.presale.services.document_suite.serializers import (
    serialize_contract_draft,
    serialize_technical_agreement,
)
from app.modules.presale.services.document_suite.technical_agreement_service import (
    collect_agreement_upstream,
    generate_technical_agreement,
)


def _require_tenant(user) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "当前用户未关联租户")
    return int(user.tenant_id)


def _doc_status(
    *,
    exists: bool,
    status: Optional[str] = None,
    sync_status: Optional[str] = None,
    reasons: Optional[list] = None,
) -> Dict[str, Any]:
    if not exists:
        return {
            "state": "MISSING",
            "label": "未生成",
            "status": None,
            "sync_status": None,
            "out_of_sync_reasons": [],
        }
    if sync_status == "OUT_OF_SYNC" or status == "OUT_OF_SYNC":
        return {
            "state": "OUT_OF_SYNC",
            "label": "失步告警",
            "status": status,
            "sync_status": "OUT_OF_SYNC",
            "out_of_sync_reasons": reasons or [],
        }
    return {
        "state": "OK",
        "label": "正常",
        "status": status,
        "sync_status": sync_status or "IN_SYNC",
        "out_of_sync_reasons": [],
    }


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


def _flow_bundle(db: Session, tenant_id: int, opportunity_id: int):
    ticket = (
        db.query(PresaleSupportTicket)
        .filter(
            PresaleSupportTicket.opportunity_id == opportunity_id,
            PresaleSupportTicket.tenant_id == tenant_id,
        )
        .order_by(PresaleSupportTicket.id.desc())
        .first()
    )
    flow = None
    if ticket:
        flow = (
            db.query(PresaleFlow)
            .filter(PresaleFlow.ticket_id == ticket.id, PresaleFlow.tenant_id == tenant_id)
            .first()
        )
    return ticket, flow


def current_upstream_hashes(db: Session, tenant_id: int, opportunity_id: int) -> Dict[str, Any]:
    """计算当前上游哈希，供失步检测使用。"""
    upstream = collect_agreement_upstream(db, tenant_id, opportunity_id)
    agreement_hash = upstream["source_hash"]

    quote = (
        db.query(Quote)
        .filter(
            Quote.opportunity_id == opportunity_id,
            Quote.tenant_id == tenant_id,
        )
        .order_by(Quote.id.desc())
        .first()
    )
    ticket, flow = _flow_bundle(db, tenant_id, opportunity_id)
    selected_tier = flow.selected_tier if flow else None
    quote_version_id = None
    total = None
    status = None
    if quote:
        quote_version_id = quote.current_version_id
        status = quote.status
    quote_snap = build_quote_snapshot(
        quote_id=quote.id if quote else None,
        quote_version_id=quote_version_id,
        selected_tier=selected_tier,
        total_amount=total,
        status=status,
    )

    agreement = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .first()
    )
    agreement_snap = {
        "id": agreement.id if agreement else None,
        "version_no": agreement.version_no if agreement else None,
        "source_hash": agreement.source_hash if agreement else None,
        "status": agreement.status if agreement else None,
    }
    contract_source = build_contract_source_snapshot(
        quote_snap,
        agreement_snap,
        None,
    )
    return {
        "agreement_hash": agreement_hash,
        "agreement_upstream": upstream,
        "quote": quote,
        "quote_snap": quote_snap,
        "contract_hash_without_template": stable_hash(contract_source),
        "ticket": ticket,
        "flow": flow,
        "freeze": upstream.get("freeze"),
    }


def mark_downstream_out_of_sync(
    db: Session, user, opportunity_id: int
) -> Dict[str, Any]:
    """检测上游变更，将下游标记为 OUT_OF_SYNC（不覆盖已定稿/已转换历史）。"""
    tenant_id = _require_tenant(user)
    opp = (
        db.query(Opportunity)
        .filter(Opportunity.id == opportunity_id, Opportunity.tenant_id == tenant_id)
        .first()
    )
    if not opp:
        raise HTTPException(404, "商机不存在或不属于当前租户")

    hashes = current_upstream_hashes(db, tenant_id, opportunity_id)
    changed: List[str] = []

    agreements = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
            PresaleTechnicalAgreement.status.in_(
                ["DRAFT", "IN_REVIEW", "FINALIZED", "OUT_OF_SYNC"]
            ),
        )
        .all()
    )
    for row in agreements:
        if row.source_hash != hashes["agreement_hash"]:
            reasons = [
                {
                    "code": "UPSTREAM_CHANGED",
                    "message": "需求冻结或技术方案已变更，技术协议与上游失步",
                    "expected_hash": hashes["agreement_hash"],
                    "actual_hash": row.source_hash,
                }
            ]
            if row.status == "FINALIZED":
                # 定稿不直接改 status，仅标 sync_status
                row.sync_status = "OUT_OF_SYNC"
                row.out_of_sync_reasons = reasons
            else:
                row.status = "OUT_OF_SYNC"
                row.sync_status = "OUT_OF_SYNC"
                row.out_of_sync_reasons = reasons
            changed.append(f"technical_agreement:{row.id}")
            db.add(row)

    drafts = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.tenant_id == tenant_id,
            PresaleContractDraft.opportunity_id == opportunity_id,
            PresaleContractDraft.is_active.is_(True),
            PresaleContractDraft.status.in_(
                ["DRAFT", "IN_REVIEW", "APPROVED", "OUT_OF_SYNC", "CONVERTED"]
            ),
        )
        .all()
    )
    for row in drafts:
        expected = stable_hash(
            build_contract_source_snapshot(
                hashes["quote_snap"],
                {
                    "id": row.technical_agreement_id,
                    "version_no": None,
                    "source_hash": hashes["agreement_hash"],
                    "status": None,
                },
                row.contract_template_id,
            )
        )
        # Also consider agreement hash drift and quote snap drift vs stored snapshot
        stored_quote = (row.source_snapshot or {}).get("quote") or {}
        stored_agreement = (row.source_snapshot or {}).get("technical_agreement") or {}
        reasons = []
        if stored_quote.get("quote_id") != hashes["quote_snap"].get("quote_id") or stored_quote.get(
            "quote_version_id"
        ) != hashes["quote_snap"].get("quote_version_id"):
            reasons.append(
                {
                    "code": "QUOTE_CHANGED",
                    "message": "上游报价版本已变更",
                }
            )
        if stored_agreement.get("source_hash") and stored_agreement.get(
            "source_hash"
        ) != hashes["agreement_hash"]:
            reasons.append(
                {
                    "code": "TECHNICAL_AGREEMENT_CHANGED",
                    "message": "关联技术协议上游已变更",
                }
            )
        if row.source_hash != expected and not reasons:
            reasons.append(
                {
                    "code": "UPSTREAM_CHANGED",
                    "message": "商务合同草稿与上游失步",
                    "expected_hash": expected,
                    "actual_hash": row.source_hash,
                }
            )
        if reasons:
            if row.status == "CONVERTED":
                row.sync_status = "OUT_OF_SYNC"
                row.out_of_sync_reasons = reasons
            else:
                row.status = "OUT_OF_SYNC"
                row.sync_status = "OUT_OF_SYNC"
                row.out_of_sync_reasons = reasons
            changed.append(f"contract_draft:{row.id}")
            db.add(row)

    db.commit()
    return {"opportunity_id": opportunity_id, "marked": changed}


def regenerate_from_upstream(
    db: Session,
    user,
    opportunity_id: int,
    *,
    target: str = "all",
    quote_id: Optional[int] = None,
    contract_template_id: Optional[int] = None,
) -> Dict[str, Any]:
    """按最新上游一键重拟新版本（保留历史，不覆盖已定稿/已审批）。"""
    tenant_id = _require_tenant(user)
    result: Dict[str, Any] = {"opportunity_id": opportunity_id}

    if target in {"all", "technical_agreement"}:
        result["technical_agreement"] = generate_technical_agreement(
            db, user, opportunity_id=opportunity_id, force_new=True
        )

    if target in {"all", "contract_draft"}:
        hashes = current_upstream_hashes(db, tenant_id, opportunity_id)
        quote = hashes["quote"]
        if quote_id:
            quote = (
                db.query(Quote)
                .filter(
                    Quote.id == quote_id,
                    Quote.opportunity_id == opportunity_id,
                    Quote.tenant_id == tenant_id,
                )
                .first()
            )
        if not quote:
            raise HTTPException(400, "无可用于重拟的批准报价单")
        result["contract_draft"] = generate_contract_draft(
            db,
            user,
            opportunity_id=opportunity_id,
            quote_id=quote.id,
            contract_template_id=contract_template_id,
            force_new=True,
        )
    return result


def get_document_suite(db: Session, user, opportunity_id: int) -> Dict[str, Any]:
    """一屏展示五件套联动状态。"""
    tenant_id = _require_tenant(user)
    opp = (
        db.query(Opportunity)
        .filter(Opportunity.id == opportunity_id, Opportunity.tenant_id == tenant_id)
        .first()
    )
    if not opp:
        raise HTTPException(404, "商机不存在或不属于当前租户")

    # 先跑失步检测，保证状态新鲜
    mark_downstream_out_of_sync(db, user, opportunity_id)

    freeze = _latest_freeze(db, tenant_id, opportunity_id)
    ticket, flow = _flow_bundle(db, tenant_id, opportunity_id)
    quote = (
        db.query(Quote)
        .filter(
            Quote.opportunity_id == opportunity_id,
            Quote.tenant_id == tenant_id,
        )
        .order_by(Quote.id.desc())
        .first()
    )

    agreement = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .first()
    )
    draft = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.tenant_id == tenant_id,
            PresaleContractDraft.opportunity_id == opportunity_id,
            PresaleContractDraft.is_active.is_(True),
        )
        .order_by(PresaleContractDraft.version_no.desc())
        .first()
    )

    requirement_doc = _doc_status(
        exists=bool(freeze),
        status="FROZEN" if freeze else None,
        sync_status="IN_SYNC" if freeze else None,
    )
    proposal_doc = _doc_status(
        exists=bool(flow and (flow.solution_id or (flow.data or {}).get("plan"))),
        status=flow.status if flow else None,
        sync_status="IN_SYNC" if flow else None,
    )
    quote_doc = _doc_status(
        exists=bool(quote),
        status=quote.status if quote else None,
        sync_status="IN_SYNC" if quote else None,
    )
    agreement_doc = _doc_status(
        exists=bool(agreement),
        status=agreement.status if agreement else None,
        sync_status=agreement.sync_status if agreement else None,
        reasons=agreement.out_of_sync_reasons if agreement else None,
    )
    contract_doc = _doc_status(
        exists=bool(draft),
        status=draft.status if draft else None,
        sync_status=draft.sync_status if draft else None,
        reasons=draft.out_of_sync_reasons if draft else None,
    )

    chain = [
        {"key": "requirement", "title": "需求拆解/冻结", **requirement_doc},
        {"key": "proposal", "title": "技术方案", **proposal_doc},
        {"key": "quote", "title": "报价方案", **quote_doc},
        {"key": "technical_agreement", "title": "技术协议", **agreement_doc},
        {"key": "commercial_contract", "title": "商务合同", **contract_doc},
    ]

    return {
        "opportunity_id": opportunity_id,
        "opportunity_name": getattr(opp, "opp_name", None),
        "chain": chain,
        "requirement_freeze": {
            "id": freeze.id,
            "version_number": freeze.version_number,
            "freeze_type": freeze.freeze_type,
        }
        if freeze
        else None,
        "ticket_id": ticket.id if ticket else None,
        "flow_id": flow.id if flow else None,
        "flow_status": flow.status if flow else None,
        "quote": {
            "id": quote.id,
            "quote_code": quote.quote_code,
            "status": quote.status,
        }
        if quote
        else None,
        "technical_agreement": serialize_technical_agreement(agreement) if agreement else None,
        "contract_draft": serialize_contract_draft(draft) if draft else None,
    }
