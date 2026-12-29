"""审计日志写入。"""

from __future__ import annotations

import json
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.inventory_aging_impairment import InvAgingAuditLog
from app.services.inventory_aging_impairment.rules import digest


def write_audit(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    action: str,
    target_type: str = "",
    target_id: Optional[int] = None,
    detail: Any = None,
    request_id: Optional[str] = None,
) -> InvAgingAuditLog:
    payload = detail if detail is not None else {}
    if not isinstance(payload, str):
        payload = json.dumps(payload, ensure_ascii=False, default=str)
    row = InvAgingAuditLog(
        tenant_id=tenant_id,
        actor_id=actor_id,
        action=action,
        target_type=target_type or "",
        target_id=target_id,
        request_id=request_id or str(uuid4()),
        digest=digest(payload),
        detail=payload[:8000],
    )
    db.add(row)
    db.flush()
    return row
