# -*- coding: utf-8 -*-
"""角色工作台通用序列化与项目判定工具。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Query, Session

from app.models.project import Project
from app.models.user import User


def tenant_id_of(user: User) -> Optional[int]:
    """读取当前用户租户 ID。"""
    return getattr(user, "tenant_id", None)


def to_date_str(value: Any) -> Optional[str]:
    """日期统一输出 YYYY-MM-DD。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value)
    return text[:10] if text else None


def to_number(value: Any) -> Optional[float]:
    """数值字段转为 JSON 友好的 float。"""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def apply_tenant(query: Query, model: Any, tenant_id: Optional[int]) -> Query:
    """按租户过滤；无 tenant_id 列时原样返回。"""
    column = getattr(model, "tenant_id", None)
    if column is None or tenant_id is None:
        return query
    return query.filter(column == tenant_id)


def project_is_delayed(project: Project) -> bool:
    """优先使用 is_delayed，否则回退 is_overdue 或计划结束日。"""
    delayed = getattr(project, "is_delayed", None)
    if delayed is not None:
        return bool(delayed)
    overdue = getattr(project, "is_overdue", None)
    if overdue is not None:
        return bool(overdue)
    planned = getattr(project, "planned_end_date", None)
    if not planned:
        return False
    actual_end = getattr(project, "actual_end_date", None)
    if actual_end:
        return actual_end > planned
    stage = getattr(project, "stage", None)
    return date.today() > planned and stage not in ("S9", "CLOSED")


def active_projects_query(db: Session, tenant_id: Optional[int]) -> Query:
    """当前租户下启用且未归档的项目。"""
    query = db.query(Project).filter(Project.is_active.is_(True))
    query = query.filter(
        (Project.is_archived.is_(False)) | (Project.is_archived.is_(None))
    )
    return apply_tenant(query, Project, tenant_id)


def serialize_pm_project(project: Project) -> dict:
    """项目经理工作台列表行。"""
    return {
        "id": project.id,
        "project_code": project.project_code,
        "project_name": project.project_name,
        "stage": project.stage,
        "health": project.health,
        "progress_pct": to_number(project.progress_pct),
        "planned_end_date": to_date_str(project.planned_end_date),
        "material_status": project.material_status,
        "shortage_items_count": project.shortage_items_count or 0,
        "kitting_rate": to_number(project.kitting_rate),
    }


def serialize_project_basic(project: Project) -> dict:
    """项目基础信息。"""
    data = serialize_pm_project(project)
    data.update(
        {
            "status": project.status,
            "pm_id": project.pm_id,
            "pm_name": project.pm_name,
            "customer_name": project.customer_name,
            "planned_start_date": to_date_str(project.planned_start_date),
            "actual_end_date": to_date_str(project.actual_end_date),
            "contract_amount": to_number(project.contract_amount),
        }
    )
    return data


def pm_shortcuts(project_id: int) -> dict:
    """项目经理工作台深链。"""
    return {
        "workbench": f"/workbench/pm?projectId={project_id}",
        "project": f"/projects/{project_id}",
        "kit": f"/projects/{project_id}/long-lead-kit",
        "margin": f"/finance/margin-cost-redline?projectId={project_id}",
        "acceptance": f"/acceptance?projectId={project_id}",
        "timesheet": "/timesheet",
    }
