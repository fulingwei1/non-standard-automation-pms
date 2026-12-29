# -*- coding: utf-8 -*-
"""全局毛利红灯榜单：按滑坡幅度、亏损额、五大漏损归因聚合。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.services.margin_waterfall.bridge import build_margin_waterfall
from app.services.margin_waterfall.constants import LEAK_KEYS, LEAK_LABELS
from app.services.project_profit_accounting.revenue import money


ZERO = Decimal("0.00")


def _rate(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= 0:
        return ZERO
    return money(numerator * Decimal("100") / denominator)


def build_redlight_board(
    db: Session,
    *,
    tenant_id: int,
    allocation_scheme: Optional[str] = None,
    limit: int = 100,
    only_erosion: bool = True,
) -> Dict[str, Any]:
    """公司级毛利红灯榜 + KPI + 五大漏损排行。"""
    projects = (
        db.query(Project)
        .filter(Project.tenant_id == tenant_id)
        .order_by(Project.id.desc())
        .limit(limit)
        .all()
    )

    items: List[Dict[str, Any]] = []
    leak_totals = {code: ZERO for code in LEAK_KEYS}
    sum_signed = ZERO
    sum_actual = ZERO
    sum_revenue = ZERO
    sum_erosion = ZERO

    for project in projects:
        row = build_margin_waterfall(
            db,
            project.id,
            tenant_id=tenant_id,
            allocation_scheme=allocation_scheme,
        )
        if row.get("error"):
            continue
        signed = money(row["signed_baseline_margin"])
        actual = money(row["actual_final_margin"])
        revenue = money(row["revenue_ex_tax"])
        erosion = money(row["margin_erosion_amount"])
        sum_signed += signed
        sum_actual += actual
        sum_revenue += revenue
        if erosion > 0:
            sum_erosion += erosion

        for leak in row.get("leak_attribution") or []:
            code = leak.get("code")
            if code in leak_totals:
                leak_totals[code] += money(leak.get("erosion_amount") or 0)

        entry = {
            "project_id": row["project_id"],
            "project_code": row["project_code"],
            "project_name": row["project_name"],
            "revenue_ex_tax": row["revenue_ex_tax"],
            "signed_baseline_margin": row["signed_baseline_margin"],
            "signed_baseline_margin_rate": row["signed_baseline_margin_rate"],
            "actual_final_margin": row["actual_final_margin"],
            "actual_final_margin_rate": row["actual_final_margin_rate"],
            "margin_erosion_amount": row["margin_erosion_amount"],
            "margin_erosion_rate_pts": row["margin_erosion_rate_pts"],
            "loss_amount": float(money(-actual)) if actual < 0 else 0.0,
            "is_loss": actual < 0,
            "is_erosion": erosion > 0,
            "after_sales_expense": (row.get("after_sales_expense") or {}).get(
                "amount", 0
            ),
            "top_leak": _top_leak(row.get("leak_attribution") or []),
            "leak_attribution": row.get("leak_attribution") or [],
        }
        if only_erosion and not (entry["is_erosion"] or entry["is_loss"]):
            continue
        items.append(entry)

    items.sort(
        key=lambda x: (
            x["is_loss"],
            x["margin_erosion_amount"],
            x["loss_amount"],
        ),
        reverse=True,
    )

    leak_rank = []
    total_leak = money(sum(leak_totals.values())) or Decimal("0.01")
    for code in LEAK_KEYS:
        amt = money(leak_totals[code])
        leak_rank.append(
            {
                "code": code,
                "label": LEAK_LABELS[code],
                "erosion_amount": float(amt),
                "share_pct": float(_rate(amt, total_leak)),
            }
        )
    leak_rank.sort(key=lambda x: x["erosion_amount"], reverse=True)

    avg_signed_rate = _rate(sum_signed, sum_revenue)
    avg_actual_rate = _rate(sum_actual, sum_revenue)

    return {
        "tenant_id": tenant_id,
        "kpi": {
            "project_count": len(projects),
            "redlight_count": len(items),
            "avg_signed_margin_rate": float(avg_signed_rate),
            "avg_actual_margin_rate": float(avg_actual_rate),
            "total_margin_erosion": float(sum_erosion),
            "total_signed_margin": float(sum_signed),
            "total_actual_margin": float(sum_actual),
            "total_revenue_ex_tax": float(sum_revenue),
        },
        "leak_ranking": leak_rank,
        "items": items,
    }


def _top_leak(attribution: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not attribution:
        return None
    best = max(attribution, key=lambda x: float(x.get("erosion_amount") or 0))
    if float(best.get("erosion_amount") or 0) <= 0:
        return None
    return {
        "code": best.get("code"),
        "label": best.get("label"),
        "erosion_amount": best.get("erosion_amount"),
        "erosion_share_pct": best.get("erosion_share_pct"),
    }
