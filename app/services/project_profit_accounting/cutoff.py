# -*- coding: utf-8 -*-
"""终验截止日解析。"""

from datetime import date, datetime
from typing import Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.project import Project
from app.services.project_profit_accounting.constants import (
    FINAL_ACCEPTANCE_DONE_STATUSES,
    FINAL_ACCEPTANCE_PASSED_RESULTS,
)


def _as_date(value) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def resolve_final_acceptance_cutoff(
    db: Session, project: Project
) -> Tuple[Optional[date], Optional[int], str]:
    """
    取终验单 FINAL 且 COMPLETED/PASSED 的验收完成日；
    回退取 Project.warranty_start_date。
    """
    query = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.project_id == project.id,
            AcceptanceOrder.acceptance_type == "FINAL",
            or_(
                AcceptanceOrder.status.in_(FINAL_ACCEPTANCE_DONE_STATUSES),
                AcceptanceOrder.overall_result.in_(FINAL_ACCEPTANCE_PASSED_RESULTS),
            ),
        )
        .order_by(
            AcceptanceOrder.officially_completed_at.desc(),
            AcceptanceOrder.actual_end_date.desc(),
            AcceptanceOrder.id.desc(),
        )
    )
    if project.tenant_id is not None:
        query = query.filter(
            or_(
                AcceptanceOrder.tenant_id == project.tenant_id,
                AcceptanceOrder.tenant_id.is_(None),
            )
        )

    for order in query.all():
        status = (order.status or "").upper()
        result = (order.overall_result or "").upper()
        done = status in FINAL_ACCEPTANCE_DONE_STATUSES or result in FINAL_ACCEPTANCE_PASSED_RESULTS
        if not done:
            continue
        cutoff = (
            _as_date(order.officially_completed_at)
            or _as_date(order.actual_end_date)
            or _as_date(order.customer_signed_at)
            or _as_date(order.planned_date)
        )
        if cutoff:
            return cutoff, order.id, "FINAL_ACCEPTANCE"

    warranty_start = _as_date(project.warranty_start_date)
    if warranty_start:
        return warranty_start, None, "WARRANTY_START"

    return None, None, "NOT_FINALIZED"


def is_post_acceptance(db: Session, project: Project, event_date: Optional[date]) -> bool:
    """判断费用发生日是否晚于终验截止日。"""
    if event_date is None:
        return False
    cutoff, _, _ = resolve_final_acceptance_cutoff(db, project)
    if cutoff is None:
        return False
    return event_date > cutoff
