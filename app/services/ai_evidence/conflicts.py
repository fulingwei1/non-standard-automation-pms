# -*- coding: utf-8 -*-
"""五类合规冲突红灯检测。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ai_evidence import AiEvidenceDocument, AiEvidenceLink
from app.models.project.core import Project
from app.services.ai_evidence.constants import (
    CONFLICT_AMOUNT,
    CONFLICT_COUNTERPARTY,
    CONFLICT_DATE,
    CONFLICT_DUP_OR_LOW,
    CONFLICT_MISSING_SEAL,
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_LOW_CONFIDENCE,
    LINK_CONFIRMED,
    SEAL_NO,
    SEAL_REQUIRED_TYPES,
    SEAL_UNKNOWN,
)


def _norm(s: Optional[str]) -> str:
    return (s or "").strip().lower().replace(" ", "")


def detect_conflicts(
    db: Session,
    *,
    tenant_id: int,
    document: AiEvidenceDocument,
    linked_project: Optional[Project] = None,
    linked_amount: Optional[Decimal] = None,
    linked_counterparty: Optional[str] = None,
    reference_dates: Optional[Dict[str, Optional[date]]] = None,
) -> List[Dict[str, Any]]:
    """产出合规红灯列表。"""
    conflicts: List[Dict[str, Any]] = []

    # 1) 缺章/缺签
    if document.doc_type in SEAL_REQUIRED_TYPES:
        if document.has_seal_or_signature in {SEAL_NO, SEAL_UNKNOWN}:
            conflicts.append(
                {
                    "code": CONFLICT_MISSING_SEAL,
                    "severity": "CRITICAL"
                    if document.has_seal_or_signature == SEAL_NO
                    else "WARNING",
                    "message": "关键外部单据未检测到签字或盖章",
                    "detail": {
                        "doc_type": document.doc_type,
                        "has_seal_or_signature": document.has_seal_or_signature,
                    },
                }
            )

    # 2) 主体不一致
    expected_cp = linked_counterparty
    if linked_project is not None:
        expected_cp = expected_cp or getattr(linked_project, "customer_name", None)
    if document.counterparty_name and expected_cp:
        a, b = _norm(document.counterparty_name), _norm(expected_cp)
        if a and b and a not in b and b not in a:
            conflicts.append(
                {
                    "code": CONFLICT_COUNTERPARTY,
                    "severity": "CRITICAL",
                    "message": "原件主体与挂接项目/合同客户主体不一致",
                    "detail": {
                        "document_counterparty": document.counterparty_name,
                        "expected_counterparty": expected_cp,
                    },
                }
            )

    # 3) 金额差异
    cmp_amount = linked_amount
    if cmp_amount is None and linked_project is not None:
        cmp_amount = getattr(linked_project, "contract_amount", None)
    if document.amount is not None and cmp_amount is not None:
        base = abs(cmp_amount) if cmp_amount != 0 else Decimal("1")
        ratio = abs(document.amount - cmp_amount) / base
        if ratio > DEFAULT_AMOUNT_TOLERANCE:
            conflicts.append(
                {
                    "code": CONFLICT_AMOUNT,
                    "severity": "CRITICAL",
                    "message": "原件金额与业务单据金额差异超阈值",
                    "detail": {
                        "document_amount": str(document.amount),
                        "business_amount": str(cmp_amount),
                        "tolerance": str(DEFAULT_AMOUNT_TOLERANCE),
                        "ratio": float(ratio),
                    },
                }
            )

    # 4) 日期异常
    refs = reference_dates or {}
    doc_date = document.doc_date
    if doc_date:
        contract_date = refs.get("contract_date")
        ship_date = refs.get("ship_date")
        if contract_date and doc_date < contract_date:
            conflicts.append(
                {
                    "code": CONFLICT_DATE,
                    "severity": "WARNING",
                    "message": "单据日期早于合同日期（疑似倒签）",
                    "detail": {
                        "doc_date": doc_date.isoformat(),
                        "contract_date": contract_date.isoformat(),
                    },
                }
            )
        if ship_date and document.doc_type == "ACCEPTANCE" and doc_date < ship_date:
            conflicts.append(
                {
                    "code": CONFLICT_DATE,
                    "severity": "CRITICAL",
                    "message": "验收日期早于发货日期（疑似倒签）",
                    "detail": {
                        "doc_date": doc_date.isoformat(),
                        "ship_date": ship_date.isoformat(),
                    },
                }
            )
        # 回单日期明显异常：未来超过 30 天
        if (doc_date - date.today()).days > 30:
            conflicts.append(
                {
                    "code": CONFLICT_DATE,
                    "severity": "WARNING",
                    "message": "单据日期明显异常（超过今天 30 天）",
                    "detail": {"doc_date": doc_date.isoformat()},
                }
            )

    # 5) 重复哈希挂接或多低置信度
    conf = document.confidence or Decimal("0")
    if conf < DEFAULT_LOW_CONFIDENCE:
        conflicts.append(
            {
                "code": CONFLICT_DUP_OR_LOW,
                "severity": "WARNING",
                "message": "关键字段识别置信度过低，需人工复核",
                "detail": {"confidence": float(conf)},
            }
        )

    # 同哈希已确认挂接多个不同业务单据
    same_hash_docs = (
        db.query(AiEvidenceDocument)
        .filter(
            AiEvidenceDocument.tenant_id == tenant_id,
            AiEvidenceDocument.file_sha256 == document.file_sha256,
            AiEvidenceDocument.id != document.id,
        )
        .all()
    )
    if same_hash_docs:
        conflicts.append(
            {
                "code": CONFLICT_DUP_OR_LOW,
                "severity": "CRITICAL",
                "message": "文件哈希与其他原件重复",
                "detail": {"other_document_ids": [d.id for d in same_hash_docs]},
            }
        )

    confirmed_links = (
        db.query(AiEvidenceLink)
        .filter(
            AiEvidenceLink.tenant_id == tenant_id,
            AiEvidenceLink.document_id == document.id,
            AiEvidenceLink.link_status == LINK_CONFIRMED,
        )
        .all()
    )
    # 同一原件确认挂接到多个不同目标类型的不同 ID（允许 PROJECT + 业务单据，不算重复）
    business_targets = [
        (lk.target_type, lk.target_id)
        for lk in confirmed_links
        if lk.target_type != "PROJECT"
    ]
    unique_business = {(t, i) for t, i in business_targets}
    if len(unique_business) > 1:
        # 检查是否同类型多单据
        by_type: Dict[str, set] = {}
        for t, i in unique_business:
            by_type.setdefault(t, set()).add(i)
        if any(len(v) > 1 for v in by_type.values()):
            conflicts.append(
                {
                    "code": CONFLICT_DUP_OR_LOW,
                    "severity": "CRITICAL",
                    "message": "同一原件已挂接多个不同业务单据",
                    "detail": {
                        "targets": [
                            {"type": t, "id": i} for t, i in unique_business
                        ]
                    },
                }
            )

    return conflicts
