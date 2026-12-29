# -*- coding: utf-8 -*-
"""质保金到期提前提醒（默认 30 天）。"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project.financial import ProjectPaymentPlan
from app.services.cashflow_risk.amounts import money
from app.services.cashflow_risk.config_service import get_or_create_config


def add_months(base: date, months: int) -> date:
    """按自然月加月份（无 dateutil 依赖）。"""
    month = base.month - 1 + int(months)
    year = base.year + month // 12
    month = month % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _warranty_due_date(
    plan: ProjectPaymentPlan,
    db: Session,
) -> Optional[date]:
    """质保金到期日：优先 planned_date；否则终验日 + 项目质保期月数。"""
    if plan.planned_date:
        return plan.planned_date

    project = None
    if plan.project_id:
        try:
            from app.models.project import Project

            project = db.query(Project).filter(Project.id == plan.project_id).first()
        except Exception:
            project = None

    final_accept = None
    months = None
    if project is not None:
        months = getattr(project, "warranty_period_months", None)
        try:
            from app.models.acceptance_compliance import AcceptanceComplianceEvidence

            rec = (
                db.query(AcceptanceComplianceEvidence)
                .filter(AcceptanceComplianceEvidence.project_id == project.id)
                .order_by(AcceptanceComplianceEvidence.id.desc())
                .first()
            )
            if rec and getattr(rec, "customer_accepted_at", None):
                final_accept = rec.customer_accepted_at
        except Exception:
            pass
        if final_accept is None:
            try:
                from app.models.shipped_goods_audit import ShippedGoodsLedger

                led = (
                    db.query(ShippedGoodsLedger)
                    .filter(ShippedGoodsLedger.project_id == project.id)
                    .order_by(ShippedGoodsLedger.id.desc())
                    .first()
                )
                if led and getattr(led, "final_accept_date", None):
                    final_accept = led.final_accept_date
            except Exception:
                pass

    if final_accept and months:
        return add_months(final_accept, int(months))
    return None


def list_upcoming_warranty(
    db: Session,
    tenant_id: int,
    *,
    as_of: Optional[date] = None,
    remind_days: Optional[int] = None,
) -> Dict[str, Any]:
    """即将到期质保金清单（提前 N 天进入，含已逾期未收）。"""
    as_of = as_of or date.today()
    cfg = get_or_create_config(db, tenant_id)
    days = int(remind_days if remind_days is not None else cfg.warranty_remind_days or 30)
    window_end = as_of + timedelta(days=days)

    q = db.query(ProjectPaymentPlan).filter(
        ProjectPaymentPlan.payment_type == "WARRANTY",
        ProjectPaymentPlan.status != "COMPLETED",
        (ProjectPaymentPlan.tenant_id == tenant_id)
        | (ProjectPaymentPlan.tenant_id.is_(None)),
    )

    items: List[Dict[str, Any]] = []
    total = Decimal("0.00")
    for plan in q.all():
        due_date = _warranty_due_date(plan, db)
        if due_date is None:
            continue
        if due_date < as_of:
            status = "OVERDUE"
        elif due_date <= window_end:
            status = "UPCOMING"
        else:
            continue
        outstanding = money(
            max(Decimal("0.00"), money(plan.planned_amount) - money(plan.actual_amount))
        )
        if outstanding <= 0:
            continue
        items.append(
            {
                "payment_plan_id": plan.id,
                "project_id": plan.project_id,
                "contract_id": plan.contract_id,
                "payment_name": plan.payment_name,
                "due_date": due_date.isoformat(),
                "days_to_due": (due_date - as_of).days,
                "planned_amount": float(money(plan.planned_amount)),
                "actual_amount": float(money(plan.actual_amount)),
                "outstanding": float(outstanding),
                "status": status,
            }
        )
        total = money(total + outstanding)

    items.sort(key=lambda x: x["due_date"])
    return {
        "as_of": as_of.isoformat(),
        "remind_days": days,
        "window_end": window_end.isoformat(),
        "total_count": len(items),
        "total_amount": float(total),
        "items": items,
    }
