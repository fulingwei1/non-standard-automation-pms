# -*- coding: utf-8 -*-
"""模块内审计日志写入。"""

from sqlalchemy.orm import Session

from app.models.credit_aging_provision import CapAuditLog


def write_audit(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    action: str,
    entity_type: str,
    entity_id: int = None,
    customer_id: int = None,
    detail: str = "",
) -> CapAuditLog:
    row = CapAuditLog(
        tenant_id=tenant_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        customer_id=customer_id,
        detail=detail or "",
    )
    db.add(row)
    return row
