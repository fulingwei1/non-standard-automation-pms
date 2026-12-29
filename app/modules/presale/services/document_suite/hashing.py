# -*- coding: utf-8 -*-
"""上游版本快照与哈希计算。"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional


def stable_hash(payload: Dict[str, Any]) -> str:
    """对结构化快照做稳定 SHA256。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_requirement_snapshot(
    *,
    freeze_id: Optional[int],
    freeze_version: Optional[int],
    freeze_type: Optional[str],
    requirements: Optional[list] = None,
) -> Dict[str, Any]:
    return {
        "kind": "requirement",
        "freeze_id": freeze_id,
        "freeze_version": freeze_version,
        "freeze_type": freeze_type,
        "requirements": requirements or [],
    }


def build_proposal_snapshot(
    *,
    proposal_id: Optional[int],
    solution_version: Optional[str],
    flow_revision: Optional[int],
    plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "kind": "proposal",
        "proposal_id": proposal_id,
        "solution_version": solution_version,
        "flow_revision": flow_revision,
        "plan": plan or {},
    }


def build_quote_snapshot(
    *,
    quote_id: Optional[int],
    quote_version_id: Optional[int],
    selected_tier: Optional[str],
    total_amount: Optional[Any] = None,
    status: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "kind": "quote",
        "quote_id": quote_id,
        "quote_version_id": quote_version_id,
        "selected_tier": selected_tier,
        "total_amount": str(total_amount) if total_amount is not None else None,
        "status": status,
    }


def build_agreement_source_snapshot(
    requirement: Dict[str, Any],
    proposal: Dict[str, Any],
) -> Dict[str, Any]:
    return {"requirement": requirement, "proposal": proposal}


def build_contract_source_snapshot(
    quote: Dict[str, Any],
    agreement: Dict[str, Any],
    template_id: Optional[int],
) -> Dict[str, Any]:
    return {
        "quote": quote,
        "technical_agreement": agreement,
        "contract_template_id": template_id,
    }
