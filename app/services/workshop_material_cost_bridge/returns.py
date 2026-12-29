"""余料退库（冲减材料成本）。"""

from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.workshop_material_cost_bridge import (
    WmcReturn,
    WmcReturnLine,
    WmcAuditEvent,
)
from .constants import RETURN_RETURNED
from .quota import money, qty, require_tenant, net_qty_map
from .readiness import next_doc_no, audit


def _load_lines(db: Session, doc: WmcReturn) -> List[WmcReturnLine]:
    return (
        db.query(WmcReturnLine)
        .filter_by(tenant_id=doc.tenant_id, return_id=doc.id)
        .order_by(WmcReturnLine.id)
        .all()
    )


def serialize_return(db: Session, doc: WmcReturn) -> dict:
    lines = _load_lines(db, doc)
    return {
        "id": doc.id,
        "doc_no": doc.doc_no,
        "project_id": doc.project_id,
        "work_order_id": doc.work_order_id,
        "machine_id": doc.machine_id,
        "status": doc.status,
        "return_date": doc.return_date,
        "applicant_id": doc.applicant_id,
        "remark": doc.remark,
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
                "source_issue_line_id": line.source_issue_line_id,
            }
            for line in lines
        ],
    }


def create_return(db: Session, user, payload) -> dict:
    tid = require_tenant(user)
    if payload.request_key:
        evt = (
            db.query(WmcAuditEvent)
            .filter_by(tenant_id=tid, request_key=payload.request_key)
            .first()
        )
        if evt and evt.entity_type == "WmcReturn":
            row = db.get(WmcReturn, evt.entity_id)
            if row and row.tenant_id == tid:
                return serialize_return(db, row)

    nets = net_qty_map(db, tid, payload.project_id, payload.work_order_id)
    for line in payload.lines:
        available = nets.get(line.material_id, qty(0))
        if qty(line.qty) > available:
            raise ValueError(
                f"退料数量超过净领用量: material={line.material_code} "
                f"request={line.qty} net={available}"
            )

    doc = WmcReturn(
        tenant_id=tid,
        doc_no=next_doc_no(db, WmcReturn, tid, "WR"),
        project_id=payload.project_id,
        work_order_id=payload.work_order_id,
        machine_id=payload.machine_id,
        status=RETURN_RETURNED,
        return_date=payload.return_date,
        applicant_id=user.id,
        remark=payload.remark or "",
    )
    db.add(doc)
    db.flush()

    for line in payload.lines:
        amount = money(qty(line.qty) * qty(line.unit_price))
        db.add(
            WmcReturnLine(
                tenant_id=tid,
                return_id=doc.id,
                material_id=line.material_id,
                material_code=line.material_code,
                material_name=line.material_name or "",
                qty=qty(line.qty),
                unit=line.unit,
                unit_price=qty(line.unit_price),
                amount=amount,
                batch_no=line.batch_no or "",
                source_issue_line_id=line.source_issue_line_id,
            )
        )

    audit(
        db,
        tid,
        user.id,
        "CREATE_RETURN",
        "WmcReturn",
        doc.id,
        detail=f"lines={len(payload.lines)}",
        request_key=payload.request_key or "",
    )
    db.commit()
    db.refresh(doc)
    return serialize_return(db, doc)


def list_returns(
    db: Session,
    tenant_id: int,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
):
    q = db.query(WmcReturn).filter_by(tenant_id=tenant_id)
    if project_id:
        q = q.filter_by(project_id=project_id)
    if status:
        q = q.filter_by(status=status)
    return q.order_by(WmcReturn.id.desc()).all()
