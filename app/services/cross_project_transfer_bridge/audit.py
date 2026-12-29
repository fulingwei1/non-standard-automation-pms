# -*- coding: utf-8 -*-
"""审计日志与幂等。"""

import json
from typing import Any, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.cross_project_transfer_bridge import CrossProjectTransferAudit
from app.services.cross_project_transfer_bridge.errors import IdempotentReplay


def write_audit(
    db: Session,
    tenant_id: int,
    action: str,
    ref_type: str,
    ref_id: int,
    request_id: str,
    actor_id: int,
    detail: Optional[dict] = None,
) -> CrossProjectTransferAudit:
    existing = (
        db.query(CrossProjectTransferAudit)
        .filter(
            CrossProjectTransferAudit.tenant_id == tenant_id,
            CrossProjectTransferAudit.action == action,
            CrossProjectTransferAudit.ref_type == ref_type,
            CrossProjectTransferAudit.ref_id == ref_id,
            CrossProjectTransferAudit.request_id == request_id,
        )
        .first()
    )
    if existing:
        raise IdempotentReplay(existing)

    row = CrossProjectTransferAudit(
        tenant_id=tenant_id,
        action=action,
        ref_type=ref_type,
        ref_id=ref_id,
        request_id=request_id,
        actor_id=actor_id,
        detail=json.dumps(detail or {}, ensure_ascii=False, default=str),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        raise IdempotentReplay({"request_id": request_id, "action": action}) from exc
    return row


def detail_dict(payload: Any) -> dict:
    if payload is None:
        return {}
    if isinstance(payload, dict):
        return payload
    return {"replay": True}
