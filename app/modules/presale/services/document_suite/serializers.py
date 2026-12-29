# -*- coding: utf-8 -*-
"""五件套实体序列化。"""

from __future__ import annotations

from typing import Any, Dict, Optional


def _dt(value) -> Optional[str]:
    return value.isoformat() if value else None


def serialize_technical_agreement(row) -> Dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "opportunity_id": row.opportunity_id,
        "ticket_id": row.ticket_id,
        "flow_id": row.flow_id,
        "requirement_freeze_id": row.requirement_freeze_id,
        "proposal_id": row.proposal_id,
        "solution_version": row.solution_version,
        "version_no": row.version_no,
        "status": row.status,
        "title": row.title,
        "content": row.content or {},
        "source_snapshot": row.source_snapshot or {},
        "source_hash": row.source_hash,
        "sync_status": row.sync_status,
        "out_of_sync_reasons": row.out_of_sync_reasons or [],
        "acceptance_synced_at": _dt(row.acceptance_synced_at),
        "acceptance_sync_ref": row.acceptance_sync_ref,
        "created_by": row.created_by,
        "finalized_by": row.finalized_by,
        "finalized_at": _dt(row.finalized_at),
        "is_active": row.is_active,
        "created_at": _dt(row.created_at),
        "updated_at": _dt(row.updated_at),
    }


def serialize_contract_draft(row) -> Dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "opportunity_id": row.opportunity_id,
        "quote_id": row.quote_id,
        "quote_version_id": row.quote_version_id,
        "selected_tier": row.selected_tier,
        "technical_agreement_id": row.technical_agreement_id,
        "contract_template_id": row.contract_template_id,
        "formal_contract_id": row.formal_contract_id,
        "version_no": row.version_no,
        "status": row.status,
        "title": row.title,
        "content": row.content or {},
        "payment_plan": row.payment_plan or [],
        "redline_deviations": row.redline_deviations or [],
        "has_blocking_deviation": bool(row.has_blocking_deviation),
        "source_snapshot": row.source_snapshot or {},
        "source_hash": row.source_hash,
        "sync_status": row.sync_status,
        "out_of_sync_reasons": row.out_of_sync_reasons or [],
        "total_amount": float(row.total_amount) if row.total_amount is not None else None,
        "tax_rate": float(row.tax_rate) if row.tax_rate is not None else None,
        "gross_margin": float(row.gross_margin) if row.gross_margin is not None else None,
        "created_by": row.created_by,
        "converted_by": row.converted_by,
        "converted_at": _dt(row.converted_at),
        "is_active": row.is_active,
        "created_at": _dt(row.created_at),
        "updated_at": _dt(row.updated_at),
    }
