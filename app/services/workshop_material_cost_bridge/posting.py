"""装配完工节点：净领料直接材料成本结转（幂等 + 红字冲回）。"""

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.project import ProjectCost
from app.models.payroll_cost import CostOrigin
from app.models.workshop_material_cost_bridge import (
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
    WmcCostPosting,
    WmcCostTrace,
    WmcAuditEvent,
)
from app.services.cost.cost_basis import sync_project_actual_cost
from app.services.payroll_cost.locking import claim, ensure_open, has_table
from .constants import (
    ISSUE_ISSUED,
    RETURN_RETURNED,
    SOURCE_MODULE,
    SOURCE_TYPE,
    SOURCE_TYPE_REV,
    ORIGIN_PREFIX,
    POST_KIND,
    REVERSE_KIND,
    POST_POSTED,
    POST_REVERSED,
)
from .quota import money, qty, require_tenant
from .readiness import next_doc_no, audit


def _origin_key(project_id: int, work_order_id: Optional[int], period: Optional[str]) -> str:
    if work_order_id:
        return f"{ORIGIN_PREFIX}WO:{work_order_id}"
    if period:
        return f"{ORIGIN_PREFIX}MONTH:{period}:P:{project_id}"
    return f"{ORIGIN_PREFIX}PROJECT:{project_id}"


def _collect_lines(
    db: Session,
    tenant_id: int,
    project_id: int,
    work_order_id: Optional[int],
    period: Optional[str],
) -> Tuple[List[dict], Decimal]:
    issue_q = (
        db.query(WmcIssue, WmcIssueLine)
        .join(WmcIssueLine, WmcIssueLine.issue_id == WmcIssue.id)
        .filter(
            WmcIssue.tenant_id == tenant_id,
            WmcIssue.project_id == project_id,
            WmcIssue.status == ISSUE_ISSUED,
        )
    )
    return_q = (
        db.query(WmcReturn, WmcReturnLine)
        .join(WmcReturnLine, WmcReturnLine.return_id == WmcReturn.id)
        .filter(
            WmcReturn.tenant_id == tenant_id,
            WmcReturn.project_id == project_id,
            WmcReturn.status == RETURN_RETURNED,
        )
    )
    if work_order_id is not None:
        issue_q = issue_q.filter(WmcIssue.work_order_id == work_order_id)
        return_q = return_q.filter(WmcReturn.work_order_id == work_order_id)
    if period:
        from sqlalchemy import cast, String

        issue_q = issue_q.filter(cast(WmcIssue.issue_date, String).like(f"{period}%"))
        return_q = return_q.filter(cast(WmcReturn.return_date, String).like(f"{period}%"))

    traces = []
    total = Decimal("0.00")
    for issue, line in issue_q.all():
        amt = money(line.amount)
        total += amt
        traces.append(
            {
                "source_type": "ISSUE",
                "source_doc_id": issue.id,
                "source_line_id": line.id,
                "material_id": line.material_id,
                "qty": str(qty(line.qty)),
                "amount": str(amt),
            }
        )
    for ret, line in return_q.all():
        amt = money(line.amount)
        total -= amt
        traces.append(
            {
                "source_type": "RETURN",
                "source_doc_id": ret.id,
                "source_line_id": line.id,
                "material_id": line.material_id,
                "qty": str(qty(line.qty)),
                "amount": str(money(-amt)),
            }
        )
    return traces, money(total)


def _fingerprint(traces: List[dict], amount: Decimal) -> str:
    raw = json.dumps({"traces": traces, "amount": str(amount)}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _serialize(row: WmcCostPosting) -> dict:
    return {
        "id": row.id,
        "posting_no": row.posting_no,
        "origin_key": row.origin_key,
        "project_id": row.project_id,
        "work_order_id": row.work_order_id,
        "machine_id": row.machine_id,
        "period": row.period,
        "kind": row.kind,
        "status": row.status,
        "amount": row.amount,
        "cost_date": row.cost_date,
        "project_cost_id": row.project_cost_id,
        "original_id": row.original_id,
        "actor_id": row.actor_id,
        "note": row.note,
    }


def post_cost(db: Session, user, payload) -> dict:
    tid = require_tenant(user)
    if not payload.work_order_id and not payload.period:
        raise ValueError("须指定 work_order_id（完工结转）或 period（按月结转）")

    if payload.request_key:
        evt = (
            db.query(WmcAuditEvent)
            .filter_by(tenant_id=tid, request_key=payload.request_key)
            .first()
        )
        if evt and evt.entity_type == "WmcCostPosting":
            row = db.get(WmcCostPosting, evt.entity_id)
            if row and row.tenant_id == tid:
                return _serialize(row)

    origin = _origin_key(payload.project_id, payload.work_order_id, payload.period)
    existing = (
        db.query(WmcCostPosting)
        .filter_by(tenant_id=tid, origin_key=origin, kind=POST_KIND)
        .first()
    )
    if existing and existing.status == POST_POSTED:
        return _serialize(existing)

    traces, amount = _collect_lines(
        db, tid, payload.project_id, payload.work_order_id, payload.period
    )
    if amount == 0 and not traces:
        raise ValueError("无可结转的净领料成本")

    cost_date = payload.cost_date or date.today()
    ensure_open(db, tid, cost_date)
    fp = _fingerprint(traces, amount)

    if has_table(db, CostOrigin):
        claim(db, tid, origin, fp, user.id)

    posting = WmcCostPosting(
        tenant_id=tid,
        posting_no=next_doc_no(db, WmcCostPosting, tid, "WP"),
        origin_key=origin,
        project_id=payload.project_id,
        work_order_id=payload.work_order_id,
        machine_id=payload.machine_id,
        period=payload.period,
        kind=POST_KIND,
        status=POST_POSTED,
        amount=amount,
        cost_date=cost_date,
        actor_id=user.id,
        fingerprint=fp,
        note=payload.note or "",
        snapshot=json.dumps({"traces": traces}, ensure_ascii=False),
    )
    db.add(posting)
    db.flush()

    cost = ProjectCost(
        tenant_id=tid,
        project_id=payload.project_id,
        machine_id=payload.machine_id,
        cost_type="MATERIAL",
        cost_category="WORKSHOP",
        cost_basis="ACTUAL",
        source_module=SOURCE_MODULE,
        source_type=SOURCE_TYPE,
        source_id=posting.id,
        source_no=posting.posting_no,
        amount=amount,
        tax_amount=0,
        cost_date=cost_date,
        description=payload.note or f"车间净领料结转 {origin}",
        created_by=user.id,
    )
    db.add(cost)
    db.flush()
    posting.project_cost_id = cost.id

    for item in traces:
        db.add(
            WmcCostTrace(
                tenant_id=tid,
                posting_id=posting.id,
                source_type=item["source_type"],
                source_doc_id=item["source_doc_id"],
                source_line_id=item["source_line_id"],
                material_id=item["material_id"],
                qty=qty(item["qty"]),
                amount=money(item["amount"]),
            )
        )

    sync_project_actual_cost(db, payload.project_id)
    audit(
        db,
        tid,
        user.id,
        "POST_COST",
        "WmcCostPosting",
        posting.id,
        detail=json.dumps({"amount": str(amount), "origin": origin}),
        request_key=payload.request_key or "",
    )
    db.commit()
    db.refresh(posting)
    return _serialize(posting)


def reverse_cost(db: Session, user, posting_id: int, payload) -> dict:
    tid = require_tenant(user)
    if payload.request_key:
        evt = (
            db.query(WmcAuditEvent)
            .filter_by(tenant_id=tid, request_key=payload.request_key)
            .first()
        )
        if evt and evt.entity_type == "WmcCostPosting":
            row = db.get(WmcCostPosting, evt.entity_id)
            if row and row.tenant_id == tid and row.kind == REVERSE_KIND:
                return _serialize(row)

    original = (
        db.query(WmcCostPosting)
        .filter_by(tenant_id=tid, id=posting_id, kind=POST_KIND)
        .first()
    )
    if not original:
        raise ValueError("结转分录不存在")
    if original.status == POST_REVERSED:
        rev = (
            db.query(WmcCostPosting)
            .filter_by(tenant_id=tid, original_id=original.id, kind=REVERSE_KIND)
            .first()
        )
        if rev:
            return _serialize(rev)
        raise ValueError("分录已冲销但缺少红字记录")

    ensure_open(db, tid, original.cost_date)
    amount = money(-original.amount)
    rev = WmcCostPosting(
        tenant_id=tid,
        posting_no=next_doc_no(db, WmcCostPosting, tid, "WP"),
        origin_key=original.origin_key,
        project_id=original.project_id,
        work_order_id=original.work_order_id,
        machine_id=original.machine_id,
        period=original.period,
        kind=REVERSE_KIND,
        status=POST_POSTED,
        amount=amount,
        cost_date=date.today(),
        original_id=original.id,
        actor_id=user.id,
        fingerprint=original.fingerprint,
        note=payload.note or f"红字冲回 {original.posting_no}",
        snapshot=original.snapshot,
    )
    db.add(rev)
    db.flush()

    cost = ProjectCost(
        tenant_id=tid,
        project_id=original.project_id,
        machine_id=original.machine_id,
        cost_type="MATERIAL",
        cost_category="WORKSHOP",
        cost_basis="ACTUAL",
        source_module=SOURCE_MODULE,
        source_type=SOURCE_TYPE_REV,
        source_id=rev.id,
        source_no=rev.posting_no,
        amount=amount,
        tax_amount=0,
        cost_date=rev.cost_date,
        description=rev.note,
        created_by=user.id,
    )
    db.add(cost)
    db.flush()
    rev.project_cost_id = cost.id
    original.status = POST_REVERSED

    sync_project_actual_cost(db, original.project_id)
    audit(
        db,
        tid,
        user.id,
        "REVERSE_COST",
        "WmcCostPosting",
        rev.id,
        detail=f"original={original.id}",
        request_key=payload.request_key or "",
    )
    db.commit()
    db.refresh(rev)
    return _serialize(rev)


def list_postings(
    db: Session,
    tenant_id: int,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
):
    q = db.query(WmcCostPosting).filter_by(tenant_id=tenant_id)
    if project_id:
        q = q.filter_by(project_id=project_id)
    if status:
        q = q.filter_by(status=status)
    return q.order_by(WmcCostPosting.id.desc()).all()
