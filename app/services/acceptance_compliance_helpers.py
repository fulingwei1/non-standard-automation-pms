# -*- coding: utf-8 -*-
"""验收合规：时间链校验、跨期检测、哈希与审计辅助。"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.date_range import get_last_month_range, get_month_range
from app.core.config import settings
from app.models.acceptance_compliance import AcceptanceComplianceAuditLog
from app.models.user import User

logger = logging.getLogger(__name__)

CUTOFF_RISK_WARNING = "CUTOFF_RISK_WARNING"
CLOSED_STATUSES = frozenset({"CLOSED", "VERIFIED"})
RELEASE_UNLOCK_STATUSES = frozenset({"READY_FOR_RELEASE", "RELEASED"})
DEFAULT_CUTOFF_DELAY_DAYS = 7


def get_cutoff_delay_threshold() -> int:
    """跨期延迟上传阈值（天），默认 7，可通过配置覆盖。"""
    return int(
        getattr(settings, "ACCEPTANCE_CUTOFF_DELAY_DAYS", DEFAULT_CUTOFF_DELAY_DAYS)
        or DEFAULT_CUTOFF_DELAY_DAYS
    )


def require_tenant_id(user: User) -> int:
    """强制要求当前用户具备租户上下文。"""
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号缺少租户上下文，无法操作验收合规数据",
        )
    return int(tid)


def compute_sha256(content: bytes) -> str:
    """计算文件内容 SHA-256 十六进制摘要。"""
    return hashlib.sha256(content).hexdigest()


def validate_timeline(
    shipped_at: Optional[date],
    logistics_signed_at: Optional[date],
    customer_accepted_at: Optional[date],
    sat_completed_at: Optional[date] = None,
) -> Tuple[bool, List[str]]:
    """
    硬校验时间链：
    customer_accepted_at >= logistics_signed_at >= shipped_at；
    有 SAT 时同时要求 customer_accepted_at >= sat_completed_at。
    """
    errors: List[str] = []
    if shipped_at and logistics_signed_at and logistics_signed_at < shipped_at:
        errors.append("物流签收日期不能早于发货日期（疑似倒签）")
    if (
        logistics_signed_at
        and customer_accepted_at
        and customer_accepted_at < logistics_signed_at
    ):
        errors.append("客户签署终验日期不能早于物流签收日期（疑似倒签）")
    if shipped_at and customer_accepted_at and customer_accepted_at < shipped_at:
        errors.append("客户签署终验日期不能早于发货日期（疑似倒签）")
    if (
        sat_completed_at
        and customer_accepted_at
        and customer_accepted_at < sat_completed_at
    ):
        errors.append("客户签署终验日期不能早于现场SAT完成日期（疑似倒签）")
    return (len(errors) == 0, errors)


def is_prior_accounting_period(
    accepted_at: date, reference: Optional[date] = None
) -> bool:
    """判断签署日是否落在参考日的上一会计期间（上月）。"""
    ref = reference or date.today()
    last_start, last_end = get_last_month_range(ref)
    return last_start <= accepted_at <= last_end


def detect_cutoff_risk(
    customer_accepted_at: Optional[date],
    uploaded_at: datetime,
    delay_threshold_days: Optional[int] = None,
) -> Tuple[Optional[str], Optional[int]]:
    """
    检测跨期/延迟上传预警。
    当签署日落在上一会计期间（或上年），且上传晚于签署日超过阈值时打标。
    """
    if not customer_accepted_at:
        return None, None
    upload_date = (
        uploaded_at.date() if isinstance(uploaded_at, datetime) else uploaded_at
    )
    delay_days = (upload_date - customer_accepted_at).days
    threshold = (
        delay_threshold_days
        if delay_threshold_days is not None
        else get_cutoff_delay_threshold()
    )
    if delay_days <= threshold:
        return None, delay_days if delay_days > 0 else None

    month_start, _ = get_month_range(upload_date)
    prior_month = is_prior_accounting_period(customer_accepted_at, upload_date)
    prior_year = customer_accepted_at.year < upload_date.year
    prior_period = customer_accepted_at < month_start and (prior_month or prior_year)
    if prior_period:
        return CUTOFF_RISK_WARNING, delay_days
    return None, delay_days


def evidence_storage_dir(tenant_id: int) -> Path:
    base = Path(getattr(settings, "UPLOAD_DIR", "uploads"))
    path = base / "acceptance_compliance" / str(tenant_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_audit_log(
    db: Session,
    *,
    tenant_id: int,
    event_type: str,
    message: str,
    severity: str = "INFO",
    actor_id: Optional[int] = None,
    acceptance_order_id: Optional[int] = None,
    release_id: Optional[int] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> AcceptanceComplianceAuditLog:
    """写入合规审计流水。"""
    row = AcceptanceComplianceAuditLog(
        tenant_id=tenant_id,
        acceptance_order_id=acceptance_order_id,
        release_id=release_id,
        actor_id=actor_id,
        event_type=event_type,
        severity=severity,
        message=message,
        detail_json=json.dumps(detail, ensure_ascii=False, default=str)
        if detail
        else None,
    )
    db.add(row)
    if severity == "CRITICAL":
        logger.error(
            "[ACCEPTANCE_COMPLIANCE_CRITICAL] tenant=%s event=%s msg=%s detail=%s",
            tenant_id,
            event_type,
            message,
            detail,
        )
    elif severity == "WARNING":
        logger.warning(
            "[ACCEPTANCE_COMPLIANCE_WARNING] tenant=%s event=%s msg=%s",
            tenant_id,
            event_type,
            message,
        )
    return row
