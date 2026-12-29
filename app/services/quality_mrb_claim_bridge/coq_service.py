# -*- coding: utf-8 -*-
"""质量失败成本（COQ）统计。"""

from collections import defaultdict
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.quality_mrb_claim_bridge import QualityCostEntry
from app.models.user import User
from app.services.quality_mrb_claim_bridge.money import money
from app.services.quality_mrb_claim_bridge.serialize import cost_dict
from app.services.quality_mrb_claim_bridge.tenant import require_tenant


def list_cost_entries(
    db: Session,
    user: User,
    *,
    project_id: Optional[int] = None,
    offset: int = 0,
    limit: int = 50,
) -> Dict[str, Any]:
    tid = require_tenant(user)
    q = db.query(QualityCostEntry).filter(QualityCostEntry.tenant_id == tid)
    if project_id is not None:
        q = q.filter(QualityCostEntry.project_id == project_id)
    total = q.count()
    rows = q.order_by(QualityCostEntry.id.desc()).offset(offset).limit(limit).all()
    return {"items": [cost_dict(r) for r in rows], "total": total}


def project_coq_stats(db: Session, user: User, project_id: Optional[int] = None) -> Dict[str, Any]:
    tid = require_tenant(user)
    q = db.query(QualityCostEntry).filter(QualityCostEntry.tenant_id == tid)
    if project_id is not None:
        q = q.filter(QualityCostEntry.project_id == project_id)
    rows = q.all()

    by_project = defaultdict(lambda: {"amount": money(0), "hours": money(0), "entries": 0})
    by_category = defaultdict(lambda: money(0))
    total = money(0)
    total_hours = money(0)

    for row in rows:
        amt = money(row.amount)
        hrs = money(row.labor_hours)
        key = row.project_id or 0
        by_project[key]["amount"] = money(by_project[key]["amount"] + amt)
        by_project[key]["hours"] = money(by_project[key]["hours"] + hrs)
        by_project[key]["entries"] += 1
        by_category[row.cost_category] = money(by_category[row.cost_category] + amt)
        total = money(total + amt)
        total_hours = money(total_hours + hrs)

    return {
        "total_amount": str(total),
        "total_labor_hours": str(total_hours),
        "by_project": [
            {
                "project_id": pid if pid else None,
                "amount": str(v["amount"]),
                "labor_hours": str(v["hours"]),
                "entries": v["entries"],
            }
            for pid, v in sorted(by_project.items(), key=lambda x: str(x[0]))
        ],
        "by_category": {k: str(v) for k, v in sorted(by_category.items())},
    }
