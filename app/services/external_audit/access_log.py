# -*- coding: utf-8 -*-
"""外部审计访问日志写入。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.external_audit import ExternalAuditAccessLog, ExternalAuditGrant


class ExternalAuditAccessLogService:
    def __init__(self, db: Session):
        self.db = db

    def write(
        self,
        *,
        tenant_id: int,
        action: str,
        grant: Optional[ExternalAuditGrant] = None,
        grant_id: Optional[int] = None,
        grant_no: Optional[str] = None,
        org_name: Optional[str] = None,
        visitor_name: Optional[str] = None,
        target_module: Optional[str] = None,
        target_path: Optional[str] = None,
        http_method: Optional[str] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        mask_level: Optional[str] = None,
        blocked: bool = False,
        block_reason: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> ExternalAuditAccessLog:
        if grant is not None:
            grant_id = grant.id
            grant_no = grant.grant_no
            org_name = grant.org_name
            visitor_name = grant.visitor_name
            mask_level = mask_level or grant.mask_level
            tenant_id = grant.tenant_id

        row = ExternalAuditAccessLog(
            tenant_id=tenant_id,
            grant_id=grant_id,
            grant_no=grant_no,
            org_name=org_name,
            visitor_name=visitor_name,
            action=action,
            target_module=target_module,
            target_path=target_path,
            http_method=http_method,
            client_ip=client_ip,
            user_agent=(user_agent or "")[:500] or None,
            mask_level=mask_level,
            blocked=bool(blocked),
            block_reason=block_reason,
            detail_json=json.dumps(detail, ensure_ascii=False) if detail else None,
            created_at=datetime.now(),
        )
        self.db.add(row)
        self.db.flush()
        return row
