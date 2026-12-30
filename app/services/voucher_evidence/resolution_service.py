# -*- coding: utf-8 -*-
"""红灯人工核销 / 补证 / 转整改闭环。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.voucher_evidence import VoucherEvidenceMatch
from app.services.voucher_evidence.constants import (
    ACTION_MANUAL_CLEAR,
    ACTION_REMEDIATE,
    ACTION_SUPPLEMENT,
    STATUS_MANUALLY_VERIFIED,
    STATUS_REMEDIATION,
)
from app.services.voucher_evidence.match_engine import link_evidence, serialize_match


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _append_audit(row: VoucherEvidenceMatch, entry: Dict[str, Any]) -> None:
    try:
        log = json.loads(row.audit_log_json or "[]")
    except json.JSONDecodeError:
        log = []
    log.append(entry)
    row.audit_log_json = json.dumps(log, ensure_ascii=False)


def resolve_match(
    db: Session,
    user: User,
    match_id: int,
    *,
    action: str,
    note: Optional[str] = None,
    evidence_id: Optional[int] = None,
) -> Dict[str, Any]:
    tenant_id = user.tenant_id
    if action == ACTION_SUPPLEMENT:
        if not evidence_id:
            raise HTTPException(400, "补挂证据必须提供 evidence_id")
        return link_evidence(db, user, match_id, evidence_id)

    row = (
        db.query(VoucherEvidenceMatch)
        .filter(
            VoucherEvidenceMatch.tenant_id == tenant_id,
            VoucherEvidenceMatch.id == match_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "勾稽记录不存在")

    if action == ACTION_MANUAL_CLEAR:
        row.status = STATUS_MANUALLY_VERIFIED
        row.primary_red_flag = None
        row.red_flag_types_json = "[]"
        row.resolution_action = ACTION_MANUAL_CLEAR
    elif action == ACTION_REMEDIATE:
        row.status = STATUS_REMEDIATION
        row.resolution_action = ACTION_REMEDIATE
    else:
        raise HTTPException(400, f"不支持的处理动作: {action}")

    row.resolution_note = note
    row.resolved_by = user.id
    row.resolved_at = _utc_now()
    _append_audit(
        row,
        {
            "action": action,
            "at": _utc_now().isoformat(),
            "by": user.id,
            "note": note,
            "status": row.status,
        },
    )
    db.commit()
    db.refresh(row)
    return serialize_match(row)
