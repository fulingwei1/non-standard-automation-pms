# -*- coding: utf-8 -*-
"""模块红黑榜质量指标聚合（终验前后费用口径分离）。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.standard_module import (
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
    ModuleUsage,
)
from app.services.standard_module.risk_service import HIGH_SEVERITIES


def apply_created_range(query, model, date_from, date_to):
    if date_from:
        start = datetime.combine(date_from, datetime.min.time())
        query = query.filter(model.created_at >= start)
    if date_to:
        end = datetime.combine(date_to, datetime.max.time().replace(microsecond=0))
        query = query.filter(model.created_at <= end)
    return query


def module_quality_stats(
    db: Session,
    tenant_id: int,
    mod: AiStandardModule,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> Dict[str, Any]:
    usages_q = db.query(ModuleUsage).filter(
        ModuleUsage.tenant_id == tenant_id,
        ModuleUsage.module_id == mod.id,
        ModuleUsage.project_id.isnot(None),
    )
    usages_q = apply_created_range(usages_q, ModuleUsage, date_from, date_to)
    usages = usages_q.all()
    project_ids = {u.project_id for u in usages if u.project_id}
    coverage = Decimal("0")
    for pid in project_ids:
        proj = db.query(Project).filter(Project.id == pid).first()
        if proj:
            coverage += Decimal(str(proj.contract_amount or 0))

    links_q = db.query(ModuleIssueLink).filter(
        ModuleIssueLink.tenant_id == tenant_id,
        ModuleIssueLink.module_id == mod.id,
    )
    links_q = apply_created_range(links_q, ModuleIssueLink, date_from, date_to)
    links = links_q.all()
    fault_count = sum(
        1
        for lk in links
        if lk.source_type == "FIELD_ISSUE"
        and (lk.status or "").upper() != "MERGED_TO_ECN"
    )
    ecn_count = sum(1 for lk in links if lk.source_type == "ECN")
    high_faults = sum(1 for lk in links if (lk.severity or "") in HIGH_SEVERITIES)

    pre_loss = Decimal("0")
    post_loss = Decimal("0")
    for lk in links:
        allocs = (
            db.query(ModuleCostAllocation)
            .filter(
                ModuleCostAllocation.tenant_id == tenant_id,
                ModuleCostAllocation.issue_link_id == lk.id,
            )
            .all()
        )
        for a in allocs:
            amt = Decimal(str(a.amount or 0))
            key = a.canonical_cost_key or ""
            if key.startswith("POST_ACCEPTANCE:"):
                post_loss += amt
            else:
                pre_loss += amt

    reuse_n = len(project_ids)
    fault_rate = round(fault_count / reuse_n, 4) if reuse_n else float(fault_count)
    return {
        "module_id": mod.id,
        "module_code": mod.module_code,
        "module_name": mod.module_name,
        "category": mod.category,
        "reuse_project_count": reuse_n,
        "coverage_amount": float(coverage),
        "fault_count": fault_count,
        "ecn_count": ecn_count,
        "high_severity_count": high_faults,
        "fault_rate": fault_rate,
        "pre_acceptance_loss": float(pre_loss),
        "post_acceptance_loss": float(post_loss),
        "quality_loss_total": float(pre_loss + post_loss),
        "note": "终验前返工计入项目成本/毛利；终验后售后单列期间费用不冲减毛利",
    }
