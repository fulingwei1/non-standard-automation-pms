# -*- coding: utf-8 -*-
"""商务合同自动拟定、红线校验与一键转正式合同。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.sales.contracts import ContractTemplate, ContractTemplateVersion
from app.models.sales.leads import Opportunity
from app.models.sales.quotes import Quote, QuoteItem, QuoteVersion
from app.modules.presale.models.document_suite import (
    PresaleContractDraft,
    PresaleTechnicalAgreement,
)
from app.modules.presale.models.lifecycle import PresaleFlow
from app.modules.presale.services.document_suite.content_builder import (
    build_contract_draft_content,
    default_payment_plan,
)
from app.modules.presale.services.document_suite.hashing import (
    build_contract_source_snapshot,
    build_quote_snapshot,
    stable_hash,
)
from app.modules.presale.services.document_suite.redline_service import (
    evaluate_redline_deviations,
    get_or_create_redline_config,
)
from app.modules.presale.services.document_suite.serializers import serialize_contract_draft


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


def _quote_for_tenant(db: Session, tenant_id: int, quote_id: int) -> Quote:
    quote = (
        db.query(Quote)
        .filter(Quote.id == quote_id, Quote.tenant_id == tenant_id)
        .first()
    )
    if not quote:
        raise HTTPException(404, "报价单不存在")
    return quote


def _resolve_quote_version(
    db: Session,
    tenant_id: int,
    quote: Quote,
    quote_version_id: Optional[int],
):
    if quote_version_id:
        version = (
            db.query(QuoteVersion)
            .filter(
                QuoteVersion.id == quote_version_id,
                QuoteVersion.tenant_id == tenant_id,
            )
            .first()
        )
        if not version or version.quote_id != quote.id:
            raise HTTPException(404, "报价版本不存在")
        return version
    if quote.current_version_id:
        version = (
            db.query(QuoteVersion)
            .filter(
                QuoteVersion.id == quote.current_version_id,
                QuoteVersion.tenant_id == tenant_id,
            )
            .first()
        )
        if version:
            return version
    version = (
        db.query(QuoteVersion)
        .filter(
            QuoteVersion.quote_id == quote.id,
            QuoteVersion.tenant_id == tenant_id,
        )
        .order_by(QuoteVersion.created_at.desc())
        .first()
    )
    if not version:
        raise HTTPException(400, "报价无可用版本")
    return version


def _latest_finalized_agreement(
    db: Session, tenant_id: int, opportunity_id: int
) -> Optional[PresaleTechnicalAgreement]:
    return (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
            PresaleTechnicalAgreement.status == "FINALIZED",
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .first()
    )


def _latest_agreement_any(
    db: Session, tenant_id: int, opportunity_id: int
) -> Optional[PresaleTechnicalAgreement]:
    finalized = _latest_finalized_agreement(db, tenant_id, opportunity_id)
    if finalized:
        return finalized
    return (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.tenant_id == tenant_id,
            PresaleTechnicalAgreement.opportunity_id == opportunity_id,
            PresaleTechnicalAgreement.is_active.is_(True),
        )
        .order_by(PresaleTechnicalAgreement.version_no.desc())
        .first()
    )


def _template_sections(
    db: Session, tenant_id: int, template_id: Optional[int]
) -> list:
    if not template_id:
        return []
    template = (
        db.query(ContractTemplate)
        .filter(
            ContractTemplate.id == template_id,
            ContractTemplate.tenant_id == tenant_id,
        )
        .first()
    )
    if not template:
        raise HTTPException(404, "合同模板不存在")
    version = None
    if template.current_version_id:
        version = (
            db.query(ContractTemplateVersion)
            .filter(
                ContractTemplateVersion.id == template.current_version_id,
                ContractTemplateVersion.tenant_id == tenant_id,
            )
            .first()
        )
    if not version:
        version = (
            db.query(ContractTemplateVersion)
            .filter(
                ContractTemplateVersion.template_id == template.id,
                ContractTemplateVersion.tenant_id == tenant_id,
            )
            .order_by(ContractTemplateVersion.id.desc())
            .first()
        )
    return (version.clause_sections if version else None) or []


def _selected_tier(db: Session, tenant_id: int, opportunity_id: int) -> Optional[str]:
    from app.modules.presale.models.core import PresaleSupportTicket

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
        return None
    flow = (
        db.query(PresaleFlow)
        .filter(PresaleFlow.ticket_id == ticket.id, PresaleFlow.tenant_id == tenant_id)
        .first()
    )
    return flow.selected_tier if flow else None


def _line_items(
    db: Session, tenant_id: int, version: QuoteVersion
) -> List[Dict[str, Any]]:
    items = (
        db.query(QuoteItem)
        .filter(
            QuoteItem.quote_version_id == version.id,
            QuoteItem.tenant_id == tenant_id,
        )
        .all()
    )
    rows = []
    for item in items:
        rows.append(
            {
                "name": getattr(item, "item_name", None) or getattr(item, "name", None),
                "quantity": float(getattr(item, "quantity", 0) or 0),
                "unit_price": float(getattr(item, "unit_price", 0) or 0),
                "total_price": float(getattr(item, "total_price", 0) or 0),
            }
        )
    return rows


def _next_version(db: Session, tenant_id: int, opportunity_id: int) -> int:
    current = (
        db.query(PresaleContractDraft.version_no)
        .filter(
            PresaleContractDraft.tenant_id == tenant_id,
            PresaleContractDraft.opportunity_id == opportunity_id,
        )
        .order_by(PresaleContractDraft.version_no.desc())
        .first()
    )
    return int(current[0]) + 1 if current else 1


def _supersede_active_drafts(db: Session, tenant_id: int, opportunity_id: int) -> None:
    rows = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.tenant_id == tenant_id,
            PresaleContractDraft.opportunity_id == opportunity_id,
            PresaleContractDraft.is_active.is_(True),
            PresaleContractDraft.status.in_(
                ["DRAFT", "IN_REVIEW", "APPROVED", "OUT_OF_SYNC"]
            ),
        )
        .all()
    )
    for row in rows:
        if row.status == "CONVERTED":
            continue
        row.status = "SUPERSEDED"
        row.is_active = False


def generate_contract_draft(
    db: Session,
    user,
    *,
    opportunity_id: int,
    quote_id: int,
    quote_version_id: Optional[int] = None,
    contract_template_id: Optional[int] = None,
    payment_plan: Optional[list] = None,
    warranty_months: int = 12,
    penalty_ratio: float = 10.0,
    force_new: bool = False,
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    opp = _opportunity(db, tenant_id, opportunity_id)
    quote = _quote_for_tenant(db, tenant_id, quote_id)
    if quote.opportunity_id != opportunity_id:
        raise HTTPException(400, "报价单与商机不匹配")
    if quote.status not in ("APPROVED", "ACCEPTED"):
        raise HTTPException(400, "仅已批准/已接受的报价可拟定商务合同")

    version = _resolve_quote_version(db, tenant_id, quote, quote_version_id)
    agreement = _latest_agreement_any(db, tenant_id, opportunity_id)
    selected_tier = _selected_tier(db, tenant_id, opportunity_id)
    total = version.amount_with_tax or version.total_price or Decimal("0")
    tax_rate = version.tax_rate or Decimal("13")
    margin = getattr(version, "gross_margin", None)

    quote_snap = build_quote_snapshot(
        quote_id=quote.id,
        quote_version_id=version.id,
        selected_tier=selected_tier,
        total_amount=total,
        status=quote.status,
    )
    agreement_snap = {
        "id": agreement.id if agreement else None,
        "version_no": agreement.version_no if agreement else None,
        "source_hash": agreement.source_hash if agreement else None,
        "status": agreement.status if agreement else None,
    }
    source = build_contract_source_snapshot(quote_snap, agreement_snap, contract_template_id)
    source_hash = stable_hash(source)

    if not force_new:
        existing = (
            db.query(PresaleContractDraft)
            .filter(
                PresaleContractDraft.tenant_id == tenant_id,
                PresaleContractDraft.opportunity_id == opportunity_id,
                PresaleContractDraft.is_active.is_(True),
                PresaleContractDraft.source_hash == source_hash,
                PresaleContractDraft.status.in_(
                    ["DRAFT", "IN_REVIEW", "APPROVED", "CONVERTED"]
                ),
            )
            .order_by(PresaleContractDraft.version_no.desc())
            .first()
        )
        if existing:
            return serialize_contract_draft(existing)

    plan = payment_plan or default_payment_plan()
    config = get_or_create_redline_config(db, tenant_id)
    deviations = evaluate_redline_deviations(
        payment_plan=plan,
        warranty_months=warranty_months,
        gross_margin=margin,
        penalty_ratio=penalty_ratio,
        config=config,
    )
    content = build_contract_draft_content(
        customer_name="",
        opportunity_name=getattr(opp, "opp_name", None) or "",
        quote_code=quote.quote_code,
        total_amount=Decimal(str(total)),
        tax_rate=Decimal(str(tax_rate)),
        line_items=_line_items(db, tenant_id, version),
        lead_days=getattr(version, "lead_days", None),
        technical_agreement_id=agreement.id if agreement else None,
        technical_agreement_version=agreement.version_no if agreement else None,
        payment_plan=plan,
        warranty_months=warranty_months,
        penalty_ratio=Decimal(str(penalty_ratio)),
        template_sections=_template_sections(db, tenant_id, contract_template_id),
    )

    _supersede_active_drafts(db, tenant_id, opportunity_id)
    version_no = _next_version(db, tenant_id, opportunity_id)
    row = PresaleContractDraft(
        tenant_id=tenant_id,
        opportunity_id=opportunity_id,
        quote_id=quote.id,
        quote_version_id=version.id,
        selected_tier=selected_tier,
        technical_agreement_id=agreement.id if agreement else None,
        contract_template_id=contract_template_id,
        version_no=version_no,
        status="DRAFT",
        title=f"商务合同草稿-{quote.quote_code}-V{version_no}",
        content=content,
        payment_plan=plan,
        redline_deviations=deviations,
        has_blocking_deviation=any(d.get("needs_special_approval") for d in deviations),
        source_snapshot=source,
        source_hash=source_hash,
        sync_status="IN_SYNC",
        total_amount=Decimal(str(total)),
        tax_rate=Decimal(str(tax_rate)),
        gross_margin=Decimal(str(margin)) if margin is not None else None,
        created_by=user.id,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_contract_draft(row)


def list_contract_drafts(
    db: Session, user, *, opportunity_id: int
) -> List[Dict[str, Any]]:
    tenant_id = _require_tenant(user)
    _opportunity(db, tenant_id, opportunity_id)
    rows = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.tenant_id == tenant_id,
            PresaleContractDraft.opportunity_id == opportunity_id,
        )
        .order_by(PresaleContractDraft.version_no.desc())
        .all()
    )
    return [serialize_contract_draft(r) for r in rows]


def get_contract_draft(db: Session, user, draft_id: int) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.id == draft_id,
            PresaleContractDraft.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "商务合同草稿不存在")
    return serialize_contract_draft(row)


def update_contract_draft_content(
    db: Session,
    user,
    draft_id: int,
    *,
    content: Optional[Dict[str, Any]] = None,
    payment_plan: Optional[list] = None,
    warranty_months: Optional[int] = None,
    penalty_ratio: Optional[float] = None,
) -> Dict[str, Any]:
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.id == draft_id,
            PresaleContractDraft.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "商务合同草稿不存在")
    if row.status in {"CONVERTED", "SUPERSEDED"}:
        raise HTTPException(400, "已转换或已替代的草稿不可编辑")
    if content is not None:
        row.content = content
    if payment_plan is not None:
        row.payment_plan = payment_plan
        if row.content:
            updated = dict(row.content)
            updated["payment_milestones"] = payment_plan
            row.content = updated
    months = warranty_months
    if months is None:
        months = int((row.content or {}).get("warranty", {}).get("months") or 12)
    penalty = penalty_ratio
    if penalty is None:
        penalty = float((row.content or {}).get("breach", {}).get("penalty_cap_ratio") or 10)
    config = get_or_create_redline_config(db, tenant_id)
    deviations = evaluate_redline_deviations(
        payment_plan=row.payment_plan or [],
        warranty_months=months,
        gross_margin=row.gross_margin,
        penalty_ratio=penalty,
        config=config,
    )
    row.redline_deviations = deviations
    row.has_blocking_deviation = any(d.get("needs_special_approval") for d in deviations)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_contract_draft(row)


def convert_draft_to_formal_contract(
    db: Session,
    user,
    draft_id: int,
    *,
    skip_g3_validation: bool = False,
    allow_special_approval: bool = False,
) -> Dict[str, Any]:
    """一键转入正式销售合同，复用 sales/contracts from-quote。"""
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleContractDraft)
        .filter(
            PresaleContractDraft.id == draft_id,
            PresaleContractDraft.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "商务合同草稿不存在")
    if row.status == "CONVERTED" and row.formal_contract_id:
        return {
            "draft": serialize_contract_draft(row),
            "contract_id": row.formal_contract_id,
            "idempotent": True,
        }
    if row.status not in {"DRAFT", "IN_REVIEW", "APPROVED"}:
        raise HTTPException(400, f"当前状态 {row.status} 不可转入正式合同")
    if row.has_blocking_deviation and not allow_special_approval:
        raise HTTPException(
            400,
            "存在需法务/管理层特批的红线偏离，请先特批或调整条款后再转正式合同",
        )

    from app.api.v1.endpoints.sales.contracts.basic import (
        ContractFromQuoteRequest,
        build_contract_from_quote,
    )

    payment_terms = _format_payment_terms(row.payment_plan or [])
    request = ContractFromQuoteRequest(
        quote_id=row.quote_id,
        quote_version_id=row.quote_version_id,
        contract_name=row.title,
        payment_terms=payment_terms,
        remark=(
            f"from_presale_contract_draft={row.id};"
            f"technical_agreement_id={row.technical_agreement_id}"
        ),
    )
    contract = build_contract_from_quote(
        db, request, user, skip_g3_validation=skip_g3_validation
    )
    row.status = "CONVERTED"
    row.formal_contract_id = contract.id
    row.converted_by = user.id
    row.converted_at = datetime.utcnow()
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "draft": serialize_contract_draft(row),
        "contract_id": contract.id,
        "contract": contract.model_dump() if hasattr(contract, "model_dump") else contract,
        "idempotent": False,
    }


def _format_payment_terms(plan: list) -> str:
    parts = []
    for item in plan:
        label = item.get("label") or item.get("type")
        ratio = item.get("ratio")
        parts.append(f"{label}{ratio}%")
    return " / ".join(parts) if parts else ""
