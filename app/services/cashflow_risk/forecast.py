# -*- coding: utf-8 -*-
"""未来 30/60/90 天回款滚动预测与高垫资排行。"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.cashflow_risk import CfrCapitalOccupationSnapshot
from app.models.project.financial import ProjectPaymentPlan
from app.services.cashflow_risk.aging_collection import list_overdue_milestones
from app.services.cashflow_risk.amounts import money
from app.services.cashflow_risk.warranty_reminder import list_upcoming_warranty


def _horizon_bucket(planned: date, as_of: date) -> Optional[str]:
    if planned < as_of:
        return None
    delta = (planned - as_of).days
    if delta <= 30:
        return "d30"
    if delta <= 60:
        return "d60"
    if delta <= 90:
        return "d90"
    return None


def cashflow_forecast(
    db: Session,
    tenant_id: int,
    *,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    as_of = as_of or date.today()
    end_90 = as_of + timedelta(days=90)

    q = db.query(ProjectPaymentPlan).filter(
        ProjectPaymentPlan.planned_date.isnot(None),
        ProjectPaymentPlan.planned_date >= as_of,
        ProjectPaymentPlan.planned_date <= end_90,
        ProjectPaymentPlan.status != "COMPLETED",
        (ProjectPaymentPlan.tenant_id == tenant_id)
        | (ProjectPaymentPlan.tenant_id.is_(None)),
    )

    horizons = {
        "d30": {"label": "未来30天", "amount": Decimal("0.00"), "count": 0, "items": []},
        "d60": {"label": "未来60天", "amount": Decimal("0.00"), "count": 0, "items": []},
        "d90": {"label": "未来90天", "amount": Decimal("0.00"), "count": 0, "items": []},
    }
    by_project: Dict[int, Decimal] = {}

    for plan in q.all():
        outstanding = money(
            max(Decimal("0.00"), money(plan.planned_amount) - money(plan.actual_amount))
        )
        if outstanding <= 0:
            continue
        bucket = _horizon_bucket(plan.planned_date, as_of)
        if not bucket:
            continue
        item = {
            "payment_plan_id": plan.id,
            "project_id": plan.project_id,
            "contract_id": plan.contract_id,
            "payment_type": plan.payment_type,
            "payment_name": plan.payment_name,
            "planned_date": plan.planned_date.isoformat(),
            "outstanding": float(outstanding),
        }
        # 累计到该 horizon 及更长 horizon（滚动口径：d60 含 d30）
        for key in ("d30", "d60", "d90"):
            if key == "d30" and bucket not in ("d30",):
                continue
            if key == "d60" and bucket not in ("d30", "d60"):
                continue
            # d90 含全部
            horizons[key]["amount"] = money(horizons[key]["amount"] + outstanding)
            horizons[key]["count"] += 1
            horizons[key]["items"].append(item)

        if plan.project_id:
            by_project[plan.project_id] = money(
                by_project.get(plan.project_id, Decimal("0")) + outstanding
            )

    overdue = list_overdue_milestones(db, tenant_id, as_of=as_of)
    warranty = list_upcoming_warranty(db, tenant_id, as_of=as_of)

    # 高垫资项目：取最近测算快照峰值排行
    snaps = (
        db.query(CfrCapitalOccupationSnapshot)
        .filter(CfrCapitalOccupationSnapshot.tenant_id == tenant_id)
        .order_by(CfrCapitalOccupationSnapshot.peak_occupation.desc())
        .limit(50)
        .all()
    )
    seen_projects = set()
    high_occupation: List[Dict[str, Any]] = []
    for s in snaps:
        key = s.project_id or f"snap-{s.id}"
        if key in seen_projects:
            continue
        seen_projects.add(key)
        high_occupation.append(
            {
                "snapshot_id": s.id,
                "project_id": s.project_id,
                "quote_id": s.quote_id,
                "scheme_name": s.scheme_name,
                "payment_scheme": s.payment_scheme,
                "peak_occupation": float(money(s.peak_occupation)),
                "net_margin_after": float(s.net_margin_after or 0),
                "risk_level": s.risk_level,
            }
        )
        if len(high_occupation) >= 10:
            break

    return {
        "as_of": as_of.isoformat(),
        "horizons": {
            k: {
                "label": v["label"],
                "amount": float(money(v["amount"])),
                "count": v["count"],
                "items": v["items"][:50],
            }
            for k, v in horizons.items()
        },
        "overdue": {
            "total_count": overdue["total_count"],
            "total_amount": overdue["total_amount"],
            "aging_buckets": {
                code: {
                    "label": data["label"],
                    "count": data["count"],
                    "amount": data["amount"],
                }
                for code, data in overdue["aging_buckets"].items()
            },
        },
        "warranty_upcoming": {
            "total_count": warranty["total_count"],
            "total_amount": warranty["total_amount"],
            "items": warranty["items"][:20],
        },
        "high_occupation_projects": high_occupation,
        "by_project": [
            {"project_id": pid, "expected_inflow": float(amt)}
            for pid, amt in sorted(by_project.items(), key=lambda x: x[1], reverse=True)[
                :20
            ]
        ],
    }


def dashboard_payload(
    db: Session,
    tenant_id: int,
    *,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    as_of = as_of or date.today()
    forecast = cashflow_forecast(db, tenant_id, as_of=as_of)
    overdue = list_overdue_milestones(db, tenant_id, as_of=as_of)
    warranty = list_upcoming_warranty(db, tenant_id, as_of=as_of)
    return {
        "as_of": as_of.isoformat(),
        "forecast": forecast,
        "aging": overdue,
        "warranty": warranty,
    }
