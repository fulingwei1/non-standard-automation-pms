"""领料单创建与超领硬门禁。"""

import json
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.workshop_material_cost_bridge import (
    WmcIssue,
    WmcIssueLine,
    WmcOverIssue,
    WmcAuditEvent,
)
from app.schemas.workshop_material_cost_bridge import OVER_ISSUE_REASONS
from .constants import (
    ISSUE_ISSUED,
    ISSUE_BLOCKED,
    OVER_PENDING,
    BLOCK_CODE,
)
from .quota import check_over_issue, money, qty, require_tenant
from .readiness import next_doc_no, audit


def _load_lines(db: Session, issue: WmcIssue) -> List[WmcIssueLine]:
    return (
        db.query(WmcIssueLine)
        .filter_by(tenant_id=issue.tenant_id, issue_id=issue.id)
        .order_by(WmcIssueLine.id)
        .all()
    )


def serialize_issue(db: Session, issue: WmcIssue) -> dict:
    lines = _load_lines(db, issue)
    return {
        "id": issue.id,
        "doc_no": issue.doc_no,
        "project_id": issue.project_id,
        "work_order_id": issue.work_order_id,
        "machine_id": issue.machine_id,
        "workshop_id": issue.workshop_id,
        "status": issue.status,
        "issue_date": issue.issue_date,
        "applicant_id": issue.applicant_id,
        "remark": issue.remark,
        "blocked_reason": issue.blocked_reason,
        "over_issue_id": issue.over_issue_id,
        "lines": [
            {
                "id": line.id,
                "material_id": line.material_id,
                "material_code": line.material_code,
                "material_name": line.material_name,
                "qty": line.qty,
                "unit": line.unit,
                "unit_price": line.unit_price,
                "amount": line.amount,
                "batch_no": line.batch_no,
                "valuation_method": line.valuation_method,
            }
            for line in lines
        ],
    }


def create_issue(db: Session, user, payload) -> dict:
    tid = require_tenant(user)
    if payload.request_key:
        evt = (
            db.query(WmcAuditEvent)
            .filter_by(tenant_id=tid, request_key=payload.request_key)
            .first()
        )
        if evt and evt.entity_type == "WmcIssue":
            row = db.get(WmcIssue, evt.entity_id)
            if row and row.tenant_id == tid:
                return serialize_issue(db, row)

    over_hits = []
    for line in payload.lines:
        is_over, planned, current, quota = check_over_issue(
            db,
            tid,
            payload.project_id,
            payload.work_order_id,
            line.material_id,
            qty(line.qty),
        )
        if is_over:
            over_hits.append((line, planned, current, quota))

    status = ISSUE_ISSUED
    blocked_reason = None

    if over_hits:
        if not payload.over_issue_reason_code:
            raise ValueError(
                f"{BLOCK_CODE}: 净领用量超出计划 BOM，须填写超领原因并提交审批"
            )
        if payload.over_issue_reason_code not in OVER_ISSUE_REASONS:
            raise ValueError(f"超领原因须为 {sorted(OVER_ISSUE_REASONS)} 之一")
        status = ISSUE_BLOCKED
        blocked_reason = BLOCK_CODE

    issue = WmcIssue(
        tenant_id=tid,
        doc_no=next_doc_no(db, WmcIssue, tid, "WI"),
        project_id=payload.project_id,
        work_order_id=payload.work_order_id,
        machine_id=payload.machine_id,
        workshop_id=payload.workshop_id,
        status=status,
        issue_date=payload.issue_date,
        applicant_id=user.id,
        remark=payload.remark or "",
        blocked_reason=blocked_reason,
    )
    db.add(issue)
    db.flush()

    for line in payload.lines:
        amount = money(qty(line.qty) * qty(line.unit_price))
        db.add(
            WmcIssueLine(
                tenant_id=tid,
                issue_id=issue.id,
                material_id=line.material_id,
                material_code=line.material_code,
                material_name=line.material_name or "",
                qty=qty(line.qty),
                unit=line.unit,
                unit_price=qty(line.unit_price),
                amount=amount,
                batch_no=line.batch_no or "",
                valuation_method=line.valuation_method,
            )
        )

    if over_hits:
        line, planned, current, _quota = over_hits[0]
        over_qty = current + qty(line.qty) - planned
        over_row = WmcOverIssue(
            tenant_id=tid,
            doc_no=next_doc_no(db, WmcOverIssue, tid, "WO"),
            project_id=payload.project_id,
            work_order_id=payload.work_order_id,
            issue_id=issue.id,
            material_id=line.material_id,
            material_code=line.material_code,
            planned_qty=planned,
            net_qty_before=current,
            request_qty=qty(line.qty),
            over_qty=over_qty,
            reason_code=payload.over_issue_reason_code,
            reason_note=payload.over_issue_reason_note or "",
            status=OVER_PENDING,
            applicant_id=user.id,
        )
        db.add(over_row)
        db.flush()
        issue.over_issue_id = over_row.id

    audit(
        db,
        tid,
        user.id,
        "CREATE_ISSUE",
        "WmcIssue",
        issue.id,
        detail=json.dumps(
            {
                "status": status,
                "over_count": len(over_hits),
                "blocked_reason": blocked_reason,
            },
            ensure_ascii=False,
        ),
        request_key=payload.request_key or "",
    )
    db.commit()
    db.refresh(issue)
    return serialize_issue(db, issue)


def list_issues(
    db: Session,
    tenant_id: int,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
):
    q = db.query(WmcIssue).filter_by(tenant_id=tenant_id)
    if project_id:
        q = q.filter_by(project_id=project_id)
    if status:
        q = q.filter_by(status=status)
    return q.order_by(WmcIssue.id.desc()).all()


def get_issue(db: Session, tenant_id: int, issue_id: int) -> Optional[dict]:
    row = db.query(WmcIssue).filter_by(tenant_id=tenant_id, id=issue_id).first()
    if not row:
        return None
    return serialize_issue(db, row)
