# -*- coding: utf-8 -*-
"""管理层工作台：异常项目、毛利排行与回款排行。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.project import Project
from app.models.sales.contracts import Contract
from app.models.user import User
from app.services.role_workbench.helpers import (
    active_projects_query,
    apply_tenant,
    project_is_delayed,
    tenant_id_of,
    to_number,
)


def _margin_dashboard(db: Session, user: User) -> Optional[Dict[str, Any]]:
    """读取毛利红线看板，失败时返回 None。"""
    try:
        from app.services.margin_cost_redline import MarginCostRedlineService

        return MarginCostRedlineService(db, user).get_dashboard()
    except Exception:
        return None


def _red_margin_ids(board: Optional[Dict[str, Any]]) -> Set[int]:
    """看板中风险等级为 RED 的项目。"""
    if not board:
        return set()
    ids: Set[int] = set()
    for row in board.get("projects") or []:
        if str(row.get("risk_level") or "").upper() != "RED":
            continue
        pid = row.get("project_id") or row.get("id")
        if pid is not None:
            ids.add(int(pid))
    return ids


def _final_unpassed_ids(
    db: Session, user: User, project_ids: List[int]
) -> Set[int]:
    """终验尚未通过的项目。"""
    if not project_ids:
        return set()
    query = db.query(AcceptanceOrder).filter(
        AcceptanceOrder.project_id.in_(project_ids),
        AcceptanceOrder.acceptance_type == "FINAL",
    )
    orders = apply_tenant(query, AcceptanceOrder, tenant_id_of(user)).all()
    blocked: Set[int] = set()
    for order in orders:
        status = (order.status or "").upper()
        result = (order.overall_result or "").upper()
        if status == "CANCELLED":
            continue
        if status != "PASSED" and result != "PASSED":
            blocked.add(order.project_id)
    return blocked


def _exception_reasons(
    project: Project, red_ids: Set[int], final_ids: Set[int]
) -> List[str]:
    """汇总异常原因。"""
    reasons: List[str] = []
    if project_is_delayed(project):
        reasons.append("延期")
    health = (project.health or "").upper()
    if health in {"H2", "H3"}:
        reasons.append(f"健康度{health}")
    if (project.shortage_items_count or 0) > 0:
        reasons.append("缺料项")
    if "缺料" in (project.material_status or ""):
        reasons.append("物料缺料")
    if project.id in red_ids:
        reasons.append("毛利红线")
    if project.id in final_ids:
        reasons.append("终验未通过")
    return reasons


def _exception_projects(
    db: Session,
    user: User,
    limit: int,
    red_ids: Set[int],
) -> List[Dict[str, Any]]:
    """筛选带异常原因的在制项目。"""
    projects = active_projects_query(db, tenant_id_of(user)).all()
    final_ids = _final_unpassed_ids(db, user, [p.id for p in projects])
    items: List[Dict[str, Any]] = []
    for project in projects:
        reasons = _exception_reasons(project, red_ids, final_ids)
        if not reasons:
            continue
        items.append(
            {
                "id": project.id,
                "code": project.project_code,
                "name": project.project_name,
                "reasons": reasons,
                "health": project.health,
                "stage": project.stage,
                "drill_path": f"/workbench/pm?projectId={project.id}",
            }
        )
        if len(items) >= limit:
            break
    return items


def _margin_ranking(
    board: Optional[Dict[str, Any]], limit: int
) -> List[Dict[str, Any]]:
    """毛利看板项目列表截取前 N 条。"""
    if not board:
        return []
    rows = list(board.get("projects") or [])
    return rows[:limit]


def _payment_ranking(db: Session, user: User, limit: int) -> List[Dict[str, Any]]:
    """按项目汇总合同已收款并取前 N。"""
    tenant_id = tenant_id_of(user)
    query = (
        db.query(
            Contract.project_id,
            func.sum(Contract.received_amount).label("received_amount"),
            func.sum(Contract.unreceived_amount).label("unreceived_amount"),
        )
        .filter(Contract.project_id.isnot(None))
        .group_by(Contract.project_id)
    )
    query = apply_tenant(query, Contract, tenant_id)
    ranked = query.order_by(func.sum(Contract.received_amount).desc()).limit(limit).all()
    project_ids = [row.project_id for row in ranked if row.project_id]
    names: Dict[int, Project] = {}
    if project_ids:
        pq = db.query(Project).filter(Project.id.in_(project_ids))
        for project in apply_tenant(pq, Project, tenant_id).all():
            names[project.id] = project
    result: List[Dict[str, Any]] = []
    for row in ranked:
        project = names.get(row.project_id)
        amount = row.received_amount if row.received_amount is not None else Decimal("0")
        unpaid = (
            row.unreceived_amount if row.unreceived_amount is not None else Decimal("0")
        )
        result.append(
            {
                "project_id": row.project_id,
                "project_code": project.project_code if project else None,
                "project_name": project.project_name if project else None,
                "received_amount": to_number(amount),
                "unreceived_amount": to_number(unpaid),
            }
        )
    return result


def get_executive_overview(
    db: Session, user: User, limit: int = 20
) -> Dict[str, Any]:
    """管理层总览：异常项目、毛利排行、回款排行。"""
    size = max(1, min(int(limit or 20), 100))
    board = _margin_dashboard(db, user)
    red_ids = _red_margin_ids(board)
    payment: List[Dict[str, Any]] = []
    try:
        payment = _payment_ranking(db, user, size)
    except Exception:
        payment = []
    return {
        "exception_projects": _exception_projects(db, user, size, red_ids),
        "margin_ranking": _margin_ranking(board, size),
        "payment_ranking": payment,
    }
