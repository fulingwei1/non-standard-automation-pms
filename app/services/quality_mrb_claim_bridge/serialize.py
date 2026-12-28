# -*- coding: utf-8 -*-
"""实体序列化。"""

from decimal import Decimal


def _num(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        return str(v)
    return v


def ncr_dict(row) -> dict:
    return {
        "id": row.id,
        "ncr_no": row.ncr_no,
        "source_type": row.source_type,
        "source_inspection_id": row.source_inspection_id,
        "material_id": row.material_id,
        "batch_no": row.batch_no,
        "project_id": row.project_id,
        "purchase_order_id": row.purchase_order_id,
        "vendor_id": row.vendor_id,
        "defect_qty": _num(row.defect_qty),
        "defect_type": row.defect_type,
        "defect_description": row.defect_description,
        "evidence_links": row.evidence_links,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def lot_dict(row) -> dict:
    return {
        "id": row.id,
        "lot_no": row.lot_no,
        "ncr_id": row.ncr_id,
        "material_id": row.material_id,
        "batch_no": row.batch_no,
        "qty": _num(row.qty),
        "status": row.status,
        "location_code": row.location_code,
        "locked": bool(row.locked),
        "released_at": row.released_at.isoformat() if row.released_at else None,
    }


def mrb_dict(row) -> dict:
    return {
        "id": row.id,
        "decision_no": row.decision_no,
        "ncr_id": row.ncr_id,
        "isolation_lot_id": row.isolation_lot_id,
        "disposition": row.disposition,
        "quality_vote": row.quality_vote,
        "engineering_vote": row.engineering_vote,
        "purchasing_vote": row.purchasing_vote,
        "production_vote": row.production_vote,
        "risk_assessment": row.risk_assessment,
        "approver_id": row.approver_id,
        "approver_sign": row.approver_sign,
        "decided_by": row.decided_by,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "remark": row.remark,
    }


def doc_dict(row) -> dict:
    return {
        "id": row.id,
        "doc_no": row.doc_no,
        "doc_type": row.doc_type,
        "ncr_id": row.ncr_id,
        "mrb_decision_id": row.mrb_decision_id,
        "project_id": row.project_id,
        "purchase_order_id": row.purchase_order_id,
        "purchase_request_id": row.purchase_request_id,
        "rework_order_id": row.rework_order_id,
        "qty": _num(row.qty),
        "amount": _num(row.amount),
        "status": row.status,
    }


def claim_dict(row) -> dict:
    return {
        "id": row.id,
        "claim_no": row.claim_no,
        "ncr_id": row.ncr_id,
        "mrb_decision_id": row.mrb_decision_id,
        "vendor_id": row.vendor_id,
        "project_id": row.project_id,
        "claim_type": row.claim_type,
        "amount": _num(row.amount),
        "evidence_links": row.evidence_links,
        "vendor_confirm_status": row.vendor_confirm_status,
        "settlement_deducted": bool(row.settlement_deducted),
        "status": row.status,
        "remark": row.remark,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def cost_dict(row) -> dict:
    return {
        "id": row.id,
        "entry_no": row.entry_no,
        "ncr_id": row.ncr_id,
        "project_id": row.project_id,
        "cost_category": row.cost_category,
        "amount": _num(row.amount),
        "labor_hours": _num(row.labor_hours),
        "source_doc_type": row.source_doc_type,
        "source_doc_id": row.source_doc_id,
        "remark": row.remark,
    }
