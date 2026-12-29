# -*- coding: utf-8 -*-
"""相似历史项目匹配（本地确定性算法，无外部 LLM 依赖）。"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.project import Machine, Project, ProjectCost
from app.models.project.customer import Customer
from app.models.project.financial import FinancialProjectCost
from app.models.timesheet import Timesheet
from app.services.cost.cost_basis import actual_project_cost_filter

# 相似度权重（总和 1.0）
WEIGHTS = {
    "equipment": 0.30,
    "industry": 0.20,
    "scale": 0.20,
    "customer": 0.15,
    "delivery_budget": 0.15,
}

HIGH_THRESHOLD = 80.0
MEDIUM_THRESHOLD = 50.0
LOW_THRESHOLD = 30.0

COST_BUCKETS = (
    "material",
    "rd_labor",
    "assembly_debug",
    "outsourcing",
    "travel",
    "packaging",
    "warranty",
    "other",
)


def _dec(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _norm(text: Optional[str]) -> str:
    return (text or "").strip().lower()


def _token_set(text: Optional[str]) -> set:
    if not text:
        return set()
    parts = re.split(r"[\s,;/|、，；]+", text.lower())
    return {p for p in parts if p}


def _similarity_level(score: float) -> str:
    if score >= HIGH_THRESHOLD:
        return "HIGH"
    if score >= MEDIUM_THRESHOLD:
        return "MEDIUM"
    if score >= LOW_THRESHOLD:
        return "LOW"
    return "MINIMAL"


def _ratio_score(a: float, b: float) -> float:
    if a <= 0 or b <= 0:
        return 50.0
    return min(a, b) / max(a, b) * 100.0


def _text_score(left: Optional[str], right: Optional[str]) -> float:
    a, b = _norm(left), _norm(right)
    if not a or not b:
        return 50.0
    if a == b:
        return 100.0
    if a in b or b in a:
        return 80.0
    ta, tb = _token_set(a), _token_set(b)
    if not ta or not tb:
        return 30.0
    overlap = len(ta & tb) / max(len(ta | tb), 1)
    return 30.0 + overlap * 70.0


def _tag_score(query_tags: Sequence[str], project: Project) -> float:
    if not query_tags:
        return _text_score(None, None)
    haystack = " ".join(
        filter(
            None,
            [
                project.industry,
                project.tags,
                project.product_category,
                project.project_type,
                project.requirements,
                project.description,
            ],
        )
    ).lower()
    if not haystack:
        return 50.0
    hits = sum(1 for tag in query_tags if tag and tag.lower() in haystack)
    return min(100.0, hits / max(len(query_tags), 1) * 100.0)


def _delivery_days(project: Project) -> Optional[int]:
    start = getattr(project, "planned_start_date", None) or getattr(
        project, "actual_start_date", None
    )
    end = getattr(project, "planned_end_date", None) or getattr(
        project, "actual_end_date", None
    )
    if start and end and isinstance(start, date) and isinstance(end, date):
        days = (end - start).days
        return days if days > 0 else None
    return None


def _scale_value(criteria: Dict[str, Any], project: Project, machine_count: int) -> Tuple[float, float]:
    """返回 (query_scale, hist_scale)，优先工位/轴数，否则机台数。"""
    q_station = criteria.get("station_count")
    q_axis = criteria.get("axis_count")
    q_machine = criteria.get("machine_count")
    query = float(q_station or q_axis or q_machine or 0)
    hist = float(machine_count or 0)
    # 从标签中粗提取工位/轴数
    tags = f"{project.tags or ''} {project.requirements or ''}"
    m_station = re.search(r"(\d+)\s*工位", tags)
    m_axis = re.search(r"(\d+)\s*轴", tags)
    if m_station:
        hist = max(hist, float(m_station.group(1)))
    if m_axis:
        hist = max(hist, float(m_axis.group(1)))
    return query, hist


def completed_projects_query(db: Session, tenant_id: int):
    """本租户已完工/已验收/已归档项目。"""
    return (
        db.query(Project)
        .filter(
            Project.tenant_id == tenant_id,
            or_(
                Project.is_active.is_(True),
                Project.is_archived.is_(True),
                Project.is_active.is_(None),
            ),
            or_(
                Project.stage == "S9",
                Project.status.in_(["COMPLETED", "CLOSED", "S9"]),
                Project.is_archived.is_(True),
            ),
            ~func.upper(func.trim(func.coalesce(Project.project_code, ""))).startswith(
                "DEMO26-PRJ-"
            ),
        )
    )


def machine_counts(db: Session, tenant_id: int, project_ids: List[int]) -> Dict[int, int]:
    if not project_ids:
        return {}
    rows = (
        db.query(Machine.project_id, func.count(Machine.id))
        .filter(Machine.tenant_id == tenant_id, Machine.project_id.in_(project_ids))
        .group_by(Machine.project_id)
        .all()
    )
    return {pid: int(cnt) for pid, cnt in rows}


def classify_cost_bucket(cost_type: Optional[str], category: Optional[str], desc: Optional[str]) -> str:
    blob = f"{cost_type or ''} {category or ''} {desc or ''}".lower()
    rules = (
        ("warranty", ("质保", "售后", "warranty")),
        ("packaging", ("包装", "运输", "物流", "shipping", "pack")),
        ("travel", ("差旅", "现场", "travel", "install")),
        ("outsourcing", ("外协", "outsourc", "委外")),
        ("assembly_debug", ("装配", "调试", "assembly", "debug", "commission")),
        ("rd_labor", ("研发", "设计", "工程", "labor", "人工", "工时")),
        ("material", ("物料", "材料", "bom", "采购", "material", "purchase")),
    )
    for bucket, keys in rules:
        if any(k in blob for k in keys):
            return bucket
    return "other"


def project_cost_breakdown(db: Session, tenant_id: int, project_id: int) -> Dict[str, float]:
    buckets = {k: 0.0 for k in COST_BUCKETS}
    costs = (
        db.query(ProjectCost)
        .filter(
            ProjectCost.tenant_id == tenant_id,
            ProjectCost.project_id == project_id,
            actual_project_cost_filter(),
        )
        .all()
    )
    for row in costs:
        bucket = classify_cost_bucket(row.cost_type, row.cost_category, row.description)
        buckets[bucket] += _dec(row.amount)

    financials = (
        db.query(FinancialProjectCost)
        .filter(
            FinancialProjectCost.tenant_id == tenant_id,
            FinancialProjectCost.project_id == project_id,
        )
        .all()
    )
    for row in financials:
        bucket = classify_cost_bucket(row.cost_type, row.cost_category, row.description)
        buckets[bucket] += _dec(row.amount)

    # 工时仅补充到研发/装配口径（金额未知时以小时*0 占位，仍返回 hours 旁路）
    hours = (
        db.query(func.coalesce(func.sum(Timesheet.hours), 0))
        .filter(
            Timesheet.tenant_id == tenant_id,
            Timesheet.project_id == project_id,
            Timesheet.status == "APPROVED",
            Timesheet.rd_project_id.is_(None),
        )
        .scalar()
    )
    buckets["approved_hours"] = _dec(hours)
    buckets["total"] = sum(v for k, v in buckets.items() if k != "approved_hours")
    return buckets


def _overrun_reasons(
    quoted: float, actual: float, breakdown: Dict[str, float]
) -> List[str]:
    reasons: List[str] = []
    if quoted > 0 and actual > quoted * 1.05:
        reasons.append(f"总成本超支 {((actual - quoted) / quoted * 100):.1f}%")
    mapping = {
        "travel": "现场调试差旅偏高",
        "outsourcing": "外协成本超预期",
        "assembly_debug": "装配调试工时超支",
        "rd_labor": "研发/设计工时超支",
        "material": "物料成本超支",
        "packaging": "包装运输费用偏高",
        "warranty": "质保/售后准备金消耗偏高",
    }
    total = breakdown.get("total") or 0.0
    if total <= 0:
        return reasons
    for key, label in mapping.items():
        share = (breakdown.get(key) or 0.0) / total
        if share >= 0.25:
            reasons.append(f"{label}（占比 {share * 100:.0f}%）")
    return reasons


def score_project(
    criteria: Dict[str, Any],
    project: Project,
    customer: Optional[Customer],
    machine_count: int,
) -> Dict[str, float]:
    equipment_score = _text_score(
        criteria.get("equipment_type"),
        project.product_category or project.project_type,
    )
    tags = list(criteria.get("process_tags") or [])
    if criteria.get("industry"):
        tags = [criteria["industry"], *tags]
    industry_score = max(
        _text_score(criteria.get("industry"), project.industry),
        _tag_score(tags, project),
    )
    q_scale, h_scale = _scale_value(criteria, project, machine_count)
    scale_score = _ratio_score(q_scale, h_scale) if q_scale > 0 else 50.0

    cust_type = criteria.get("customer_type")
    hist_type = None
    if customer is not None:
        hist_type = customer.customer_type or customer.customer_level
    customer_score = _text_score(cust_type, hist_type)

    delivery_score = 50.0
    q_days = criteria.get("delivery_days")
    h_days = _delivery_days(project)
    if q_days and h_days:
        delivery_score = _ratio_score(float(q_days), float(h_days))

    budget_score = 50.0
    bmin = criteria.get("budget_min")
    bmax = criteria.get("budget_max")
    amount = _dec(
        getattr(project, "contract_amount", None) or getattr(project, "budget_amount", None)
    )
    if amount > 0 and (bmin or bmax):
        low = float(bmin or amount * 0.7)
        high = float(bmax or amount * 1.3)
        if low <= amount <= high:
            budget_score = 100.0
        else:
            mid = (low + high) / 2.0
            budget_score = _ratio_score(amount, mid)

    delivery_budget = (delivery_score + budget_score) / 2.0
    total = (
        equipment_score * WEIGHTS["equipment"]
        + industry_score * WEIGHTS["industry"]
        + scale_score * WEIGHTS["scale"]
        + customer_score * WEIGHTS["customer"]
        + delivery_budget * WEIGHTS["delivery_budget"]
    )
    return {
        "total_score": round(total, 2),
        "equipment_score": round(equipment_score, 2),
        "industry_score": round(industry_score, 2),
        "scale_score": round(scale_score, 2),
        "customer_score": round(customer_score, 2),
        "delivery_budget_score": round(delivery_budget, 2),
    }


def find_similar_projects(
    db: Session,
    tenant_id: int,
    criteria: Dict[str, Any],
    top_n: int = 5,
    min_similarity: float = 30.0,
) -> List[Dict[str, Any]]:
    projects = completed_projects_query(db, tenant_id).all()
    if not projects:
        return []

    ids = [p.id for p in projects]
    counts = machine_counts(db, tenant_id, ids)
    customer_ids = [p.customer_id for p in projects if p.customer_id]
    customers = {}
    if customer_ids:
        customers = {
            c.id: c
            for c in db.query(Customer)
            .filter(Customer.tenant_id == tenant_id, Customer.id.in_(customer_ids))
            .all()
        }

    results: List[Dict[str, Any]] = []
    for project in projects:
        mcount = counts.get(project.id, 0)
        scores = score_project(criteria, project, customers.get(project.customer_id), mcount)
        if scores["total_score"] < min_similarity:
            continue
        breakdown = project_cost_breakdown(db, tenant_id, project.id)
        quoted = _dec(project.budget_amount) or _dec(project.contract_amount)
        contract = _dec(project.contract_amount)
        actual = breakdown.get("total") or _dec(project.actual_cost)
        margin = None
        if contract > 0:
            margin = round((contract - actual) / contract * 100.0, 2)
        station = None
        tags = f"{project.tags or ''} {project.requirements or ''}"
        m_station = re.search(r"(\d+)\s*工位", tags)
        if m_station:
            station = int(m_station.group(1))
        results.append(
            {
                "project_id": project.id,
                "project_code": project.project_code,
                "project_name": project.project_name,
                "similarity_score": scores["total_score"],
                "similarity_level": _similarity_level(scores["total_score"]),
                "score_breakdown": {
                    k: v for k, v in scores.items() if k != "total_score"
                },
                "equipment_type": project.product_category,
                "industry": project.industry,
                "customer_type": getattr(
                    customers.get(project.customer_id), "customer_type", None
                ),
                "machine_count": mcount,
                "station_count": station,
                "delivery_days": _delivery_days(project),
                "quoted_amount": quoted or None,
                "contract_amount": contract or None,
                "actual_cost_total": round(actual, 2),
                "cost_breakdown": {k: round(v, 2) for k, v in breakdown.items()},
                "actual_margin_pct": margin,
                "overrun_reasons": _overrun_reasons(quoted, actual, breakdown),
                "stage": project.stage,
                "status": project.status,
            }
        )

    results.sort(key=lambda x: x["similarity_score"], reverse=True)
    return results[:top_n]
