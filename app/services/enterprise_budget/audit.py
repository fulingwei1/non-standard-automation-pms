# -*- coding: utf-8 -*-
"""不可变审计日志写入。"""

import json
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.enterprise_budget import EnterpriseBudgetAuditLog


def write_audit(
    db: Session,
    *,
    tenant_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    actor_id: int,
    detail: Optional[Dict[str, Any]] = None,
) -> EnterpriseBudgetAuditLog:
    """写入审计日志（无 update 路径）。"""
    row = EnterpriseBudgetAuditLog(
        tenant_id=tenant_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        detail=json.dumps(detail, ensure_ascii=False, default=str) if detail else None,
        created_at=datetime.now(),
    )
    db.add(row)
    db.flush()
    return row
