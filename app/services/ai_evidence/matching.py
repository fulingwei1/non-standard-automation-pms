# -*- coding: utf-8 -*-
"""证据自动匹配候选打分。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ai_evidence import AiEvidenceDocument
from app.models.project.core import Project
from app.services.ai_evidence.constants import (
    AUTO_MATCH_THRESHOLD,
    CANDIDATE_THRESHOLD,
    DEFAULT_AMOUNT_TOLERANCE,
    DOC_TYPE_ACCEPTANCE,
    DOC_TYPE_CONTRACT,
    DOC_TYPE_INVOICE,
    LINK_AUTO,
    LINK_CANDIDATE,
    TARGET_ACCEPTANCE,
    TARGET_CONTRACT,
    TARGET_INVOICE,
    TARGET_PROJECT,
)


def _norm(s: Optional[str]) -> str:
    return (s or "").strip().lower().replace(" ", "")


def _amount_close(
    a: Optional[Decimal], b: Optional[Decimal], tol: Decimal = DEFAULT_AMOUNT_TOLERANCE
) -> bool:
    if a is None or b is None:
        return False
    if b == 0:
        return a == 0
    return abs(a - b) / abs(b) <= tol


def _score_project(doc: AiEvidenceDocument, project: Project) -> Dict[str, Any]:
    reasons: List[str] = []
    score = Decimal("0")
    cp_doc = _norm(doc.counterparty_name)
    cp_proj = _norm(getattr(project, "customer_name", None))
    if cp_doc and cp_proj:
        if cp_doc == cp_proj or cp_doc in cp_proj or cp_proj in cp_doc:
            score += Decimal("0.40")
            reasons.append("counterparty_name")
    if doc.doc_no and getattr(project, "project_code", None):
        if _norm(doc.doc_no) == _norm(project.project_code):
            score += Decimal("0.35")
            reasons.append("doc_no=project_code")
    if _amount_close(doc.amount, getattr(project, "contract_amount", None)):
        score += Decimal("0.25")
        reasons.append("amount")
    return {
        "target_type": TARGET_PROJECT,
        "target_id": project.id,
        "target_ref": project.project_code,
        "project_id": project.id,
        "project_name": getattr(project, "project_name", None)
        or getattr(project, "name", None),
        "counterparty_name": getattr(project, "customer_name", None),
        "amount": getattr(project, "contract_amount", None),
        "doc_date": None,
        "match_score": min(Decimal("1"), score),
        "match_reasons": reasons,
    }


def _score_acceptance(doc: AiEvidenceDocument, order: Any) -> Dict[str, Any]:
    reasons: List[str] = []
    score = Decimal("0")
    order_no = getattr(order, "order_no", None)
    if doc.doc_no and order_no and _norm(doc.doc_no) == _norm(order_no):
        score += Decimal("0.55")
        reasons.append("doc_no")
    if _amount_close(doc.amount, getattr(order, "amount", None)):
        score += Decimal("0.25")
        reasons.append("amount")
    project_id = getattr(order, "project_id", None)
    return {
        "target_type": TARGET_ACCEPTANCE,
        "target_id": order.id,
        "target_ref": order_no,
        "project_id": project_id,
        "project_name": None,
        "counterparty_name": getattr(order, "customer_name", None),
        "amount": getattr(order, "amount", None),
        "doc_date": getattr(order, "acceptance_date", None),
        "match_score": min(Decimal("1"), score),
        "match_reasons": reasons,
    }


def find_match_candidates(
    db: Session,
    *,
    tenant_id: int,
    document: AiEvidenceDocument,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """按单号/主体/金额检索本租户候选并打分。"""
    candidates: List[Dict[str, Any]] = []

    # 项目
    projects = (
        db.query(Project)
        .filter(Project.tenant_id == tenant_id)
        .limit(200)
        .all()
    )
    for p in projects:
        item = _score_project(document, p)
        if item["match_score"] >= CANDIDATE_THRESHOLD:
            candidates.append(item)

    # 验收单（若模型可用）
    try:
        from app.models.acceptance import AcceptanceOrder

        q = db.query(AcceptanceOrder)
        # tenant_id 可能存在于验收单
        if hasattr(AcceptanceOrder, "tenant_id"):
            q = q.filter(AcceptanceOrder.tenant_id == tenant_id)
        orders = q.limit(200).all()
        for order in orders:
            if document.doc_type not in {
                DOC_TYPE_ACCEPTANCE,
                DOC_TYPE_UNKNOWN,
                DOC_TYPE_CONTRACT,
            }:
                # 仍允许跨类型弱匹配，但主要在相关类型时提升
                pass
            item = _score_acceptance(document, order)
            if item["match_score"] >= CANDIDATE_THRESHOLD:
                candidates.append(item)
    except Exception:  # noqa: BLE001
        pass

    # 销售合同（business_support，可选）
    try:
        from app.models.business_support.sales_order import SalesOrder

        q = db.query(SalesOrder)
        if hasattr(SalesOrder, "tenant_id"):
            q = q.filter(SalesOrder.tenant_id == tenant_id)
        for so in q.limit(100).all():
            reasons: List[str] = []
            score = Decimal("0")
            cno = getattr(so, "contract_no", None) or getattr(so, "order_no", None)
            if document.doc_no and cno and _norm(document.doc_no) == _norm(cno):
                score += Decimal("0.55")
                reasons.append("doc_no")
            if _amount_close(document.amount, getattr(so, "total_amount", None)):
                score += Decimal("0.25")
                reasons.append("amount")
            if score >= CANDIDATE_THRESHOLD:
                target = (
                    TARGET_CONTRACT
                    if document.doc_type == DOC_TYPE_CONTRACT
                    else (
                        TARGET_INVOICE
                        if document.doc_type == DOC_TYPE_INVOICE
                        else TARGET_CONTRACT
                    )
                )
                candidates.append(
                    {
                        "target_type": target,
                        "target_id": so.id,
                        "target_ref": cno,
                        "project_id": getattr(so, "project_id", None),
                        "project_name": None,
                        "counterparty_name": getattr(so, "customer_name", None),
                        "amount": getattr(so, "total_amount", None),
                        "doc_date": getattr(so, "order_date", None),
                        "match_score": min(Decimal("1"), score),
                        "match_reasons": reasons,
                    }
                )
    except Exception:  # noqa: BLE001
        pass

    candidates.sort(key=lambda x: x["match_score"], reverse=True)
    for c in candidates:
        c["link_status"] = (
            LINK_AUTO if c["match_score"] >= AUTO_MATCH_THRESHOLD else LINK_CANDIDATE
        )
    return candidates[:limit]
