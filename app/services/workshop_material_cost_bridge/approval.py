"""超领审批放行。"""

from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session
from app.models.workshop_material_cost_bridge import WmcOverIssue, WmcIssue, WmcAuditEvent
from .constants import (
    OVER_PENDING,
    OVER_APPROVED,
    OVER_REJECTED,
    ISSUE_ISSUED,
    ISSUE_CANCELLED,
    ISSUE_BLOCKED,
)
from .quota import require_tenant
from .readiness import audit
from .issue import serialize_issue


def list_over_issues(
    db: Session,
    tenant_id: int,
    status: Optional[str] = None,
    project_id: Optional[int] = None,
):
    q = db.query(WmcOverIssue).filter_by(tenant_id=tenant_id)
    if status:
        q = q.filter_by(status=status)
    if project_id:
        q = q.filter_by(project_id=project_id)
    return q.order_by(WmcOverIssue.id.desc()).all()


def decide_over_issue(db: Session, user, over_id: int, payload) -> dict:
    tid = require_tenant(user)
    if payload.request_key:
        evt = (
            db.query(WmcAuditEvent)
            .filter_by(tenant_id=tid, request_key=payload.request_key)
            .first()
        )
        if evt and evt.entity_type == "WmcOverIssue":
            row = db.get(WmcOverIssue, evt.entity_id)
            if row and row.tenant_id == tid:
                return serialize_over_issue(row)

    row = db.query(WmcOverIssue).filter_by(tenant_id=tid, id=over_id).first()
    if not row:
        raise ValueError("超领单不存在")
    if row.status != OVER_PENDING:
        raise ValueError(f"超领单状态不可审批: {row.status}")
    if row.applicant_id == user.id and not getattr(user, "is_superuser", False):
        raise ValueError("申请人不可自审超领单")

    if payload.approve:
        row.status = OVER_APPROVED
        if row.issue_id:
            issue = db.query(WmcIssue).filter_by(tenant_id=tid, id=row.issue_id).first()
            if issue and issue.status == ISSUE_BLOCKED:
                issue.status = ISSUE_ISSUED
                issue.blocked_reason = None
    else:
        row.status = OVER_REJECTED
        if row.issue_id:
            issue = db.query(WmcIssue).filter_by(tenant_id=tid, id=row.issue_id).first()
            if issue and issue.status == ISSUE_BLOCKED:
                issue.status = ISSUE_CANCELLED

    row.reviewer_id = user.id
    row.reviewed_at = datetime.now()
    row.review_note = payload.review_note or ""
    audit(
        db,
        tid,
        user.id,
        "APPROVE_OVER" if payload.approve else "REJECT_OVER",
        "WmcOverIssue",
        row.id,
        detail=row.status,
        request_key=payload.request_key or "",
    )
    db.commit()
    db.refresh(row)
    result = serialize_over_issue(row)
    if row.issue_id:
        issue = db.query(WmcIssue).filter_by(tenant_id=tid, id=row.issue_id).first()
        if issue:
            result["issue"] = serialize_issue(db, issue)
    return result


def serialize_over_issue(row: WmcOverIssue) -> dict:
    return {
        "id": row.id,
        "doc_no": row.doc_no,
        "project_id": row.project_id,
        "work_order_id": row.work_order_id,
        "issue_id": row.issue_id,
        "material_id": row.material_id,
        "material_code": row.material_code,
        "planned_qty": row.planned_qty,
        "net_qty_before": row.net_qty_before,
        "request_qty": row.request_qty,
        "over_qty": row.over_qty,
        "reason_code": row.reason_code,
        "reason_note": row.reason_note,
        "status": row.status,
        "applicant_id": row.applicant_id,
        "reviewer_id": row.reviewer_id,
        "reviewed_at": row.reviewed_at,
        "review_note": row.review_note,
    }
