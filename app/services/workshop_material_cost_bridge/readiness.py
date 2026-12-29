"""表就绪检查与编号工具。"""

from datetime import datetime
from sqlalchemy import inspect, func
from app.models.workshop_material_cost_bridge import (
    WmcBomQuota,
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
    WmcOverIssue,
    WmcCostPosting,
    WmcCostTrace,
    WmcAuditEvent,
)

REQUIRED_MODELS = (
    WmcBomQuota,
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
    WmcOverIssue,
    WmcCostPosting,
    WmcCostTrace,
    WmcAuditEvent,
)


def has_table(db, model) -> bool:
    return inspect(db.connection()).has_table(model.__tablename__)


def tables_ready(db) -> bool:
    return all(has_table(db, model) for model in REQUIRED_MODELS)


def _number_column(model):
    if hasattr(model, "doc_no"):
        return model.doc_no
    if hasattr(model, "posting_no"):
        return model.posting_no
    raise AttributeError(f"{model} 缺少编号字段")


def next_doc_no(db, model, tenant_id: int, prefix: str) -> str:
    today = datetime.now().strftime("%y%m%d")
    like = f"{prefix}{today}%"
    col = _number_column(model)
    last = (
        db.query(func.max(col))
        .filter(model.tenant_id == tenant_id, col.like(like))
        .scalar()
    )
    seq = 1
    if last and len(last) >= len(prefix) + 6:
        try:
            seq = int(last[-3:]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{today}{seq:03d}"


def audit(
    db,
    tenant_id,
    actor_id,
    action,
    entity_type,
    entity_id,
    detail="",
    request_key="",
):
    key = request_key or f"{action}:{entity_type}:{entity_id}:{datetime.now().timestamp()}"
    existing = (
        db.query(WmcAuditEvent)
        .filter_by(tenant_id=tenant_id, request_key=key)
        .first()
    )
    if existing:
        return existing
    row = WmcAuditEvent(
        tenant_id=tenant_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_key=key,
        detail=detail if isinstance(detail, str) else str(detail),
    )
    db.add(row)
    db.flush()
    return row
