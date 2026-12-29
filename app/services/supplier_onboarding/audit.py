# -*- coding: utf-8 -*-
"""供应商准入审计日志写入。"""

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.supplier_onboarding import SupplierOnboardingAuditLog


def write_audit_log(
    db: Session,
    *,
    tenant_id: int,
    entity_type: str,
    entity_id: int,
    action: str,
    actor_id: Optional[int] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> SupplierOnboardingAuditLog:
    """写入一条审计日志并 flush。"""
    log = SupplierOnboardingAuditLog(
        tenant_id=tenant_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor_id=actor_id,
        detail=json.dumps(detail or {}, ensure_ascii=False),
    )
    db.add(log)
    db.flush()
    return log
