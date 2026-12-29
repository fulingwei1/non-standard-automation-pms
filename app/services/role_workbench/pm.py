# -*- coding: utf-8 -*-
"""项目经理工作台：项目列表与单项目聚合。"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.project import Project
from app.models.user import User
from app.services.role_workbench.helpers import (
    active_projects_query,
    apply_tenant,
    pm_shortcuts,
    project_is_delayed,
    serialize_pm_project,
    serialize_project_basic,
    tenant_id_of,
    to_number,
)


def list_pm_projects(db: Session, user: User) -> List[Dict[str, Any]]:
    """列出当前租户可见的在制项目。"""
    rows = (
        active_projects_query(db, tenant_id_of(user))
        .order_by(Project.id.desc())
        .all()
    )
    return [serialize_pm_project(row) for row in rows]


def load_tenant_project(db: Session, user: User, project_id: int) -> Project:
    """按租户加载项目，不存在则 404。"""
    query = db.query(Project).filter(Project.id == project_id)
    project = apply_tenant(query, Project, tenant_id_of(user)).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


def _kit_summary(db: Session, user: User, project: Project) -> Dict[str, Any]:
    """齐套红绿灯摘要；评估失败时仅回落项目物料字段。"""
    summary: Dict[str, Any] = {
        "kitting_rate": to_number(project.kitting_rate),
        "material_status": project.material_status,
        "shortage_items_count": project.shortage_items_count or 0,
        "traffic_light": None,
        "available": False,
    }
    try:
        from app.services.long_lead_kit import LongLeadKitService

        result = LongLeadKitService(db, tenant_id_of(user)).evaluate_project(
            project.id, persist=False
        )
        summary.update(
            {
                "available": True,
                "traffic_light": result.get("traffic_light"),
                "red_count": result.get("red_count"),
                "yellow_count": result.get("yellow_count"),
                "green_count": result.get("green_count"),
                "long_lead_kit_rate": result.get("long_lead_kit_rate"),
                "bottleneck_count": result.get("bottleneck_count"),
            }
        )
    except Exception:
        summary["available"] = False
    return summary


def _margin_summary(db: Session, user: User, project_id: int) -> Dict[str, Any]:
    """毛利下钻；无权限或失败时标记不可用。"""
    try:
        from app.services.margin_cost_redline import MarginCostRedlineService

        data = MarginCostRedlineService(db, user).get_project_drilldown(project_id)
        payload = {"available": True}
        payload.update(data)
        return payload
    except Exception:
        return {"available": False}


def _acceptance_summary(
    db: Session, user: User, project_id: int
) -> Dict[str, Any]:
    """按验收类型与状态汇总，并标记终验阻塞/待处理。"""
    query = db.query(AcceptanceOrder).filter(AcceptanceOrder.project_id == project_id)
    orders = apply_tenant(query, AcceptanceOrder, tenant_id_of(user)).all()
    by_type: Dict[str, Dict[str, int]] = {}
    final_blocked = False
    final_pending = False
    for order in orders:
        acc_type = order.acceptance_type or "UNKNOWN"
        status = (order.status or "UNKNOWN").upper()
        bucket = by_type.setdefault(acc_type, {})
        bucket[status] = bucket.get(status, 0) + 1
        if acc_type != "FINAL":
            continue
        if status in {"FAILED", "BLOCKED"}:
            final_blocked = True
        if status in {"DRAFT", "PENDING", "IN_PROGRESS"}:
            final_pending = True
        if (order.overall_result or "").upper() == "FAILED":
            final_blocked = True

    def _type_status(acc_type: str) -> str:
        bucket = by_type.get(acc_type) or {}
        if not bucket:
            return "—"
        for preferred in ("PASSED", "FAILED", "BLOCKED", "IN_PROGRESS", "PENDING", "DRAFT"):
            if preferred in bucket:
                return preferred
        return next(iter(bucket.keys()))

    final_status = _type_status("FINAL")
    if final_blocked:
        final_status = "BLOCKED"
    elif final_pending and final_status == "—":
        final_status = "PENDING"

    return {
        "total": len(orders),
        "by_type": by_type,
        "final_blocked": final_blocked,
        "final_pending": final_pending,
        "final_status": final_status,
        "fat_status": _type_status("FAT"),
        "sat_status": _type_status("SAT"),
        "orders": [
            {
                "id": item.id,
                "order_no": item.order_no,
                "acceptance_type": item.acceptance_type,
                "status": item.status,
                "overall_result": item.overall_result,
            }
            for item in orders
        ],
    }


def _risk_notes(project: Project, delayed: bool) -> Dict[str, Any]:
    """健康度与延期构成的轻量风险说明。"""
    notes: List[str] = []
    health = (project.health or "").upper()
    if health in {"H2", "H3"}:
        notes.append(f"健康度为 {health}")
    if delayed:
        notes.append("项目已延期")
    shortage = project.shortage_items_count or 0
    if shortage > 0:
        notes.append(f"缺料 {shortage} 项")
    material = project.material_status or ""
    if "缺料" in material:
        notes.append("物料状态为缺料")
    return {
        "health": project.health,
        "is_delayed": delayed,
        "at_risk": bool(notes),
        "notes": notes,
        "items": [{"title": note, "reason": note} for note in notes],
    }


def get_pm_summary(db: Session, user: User, project_id: int) -> Dict[str, Any]:
    """聚合单项目进度、齐套、风险、毛利、验收与快捷入口。"""
    project = load_tenant_project(db, user, project_id)
    delayed = project_is_delayed(project)
    return {
        "project": serialize_project_basic(project),
        "progress": {
            "progress_pct": to_number(project.progress_pct),
            "stage": project.stage,
            "health": project.health,
            "is_delayed": delayed,
            "planned_end_date": (
                project.planned_end_date.isoformat()
                if project.planned_end_date
                else None
            ),
        },
        "kit": _kit_summary(db, user, project),
        "risks": _risk_notes(project, delayed),
        "margin": _margin_summary(db, user, project_id),
        "acceptance": _acceptance_summary(db, user, project_id),
        "shortcuts": pm_shortcuts(project_id),
    }
