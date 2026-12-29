# -*- coding: utf-8 -*-
"""
质保期判定与起算日计算。

规则：优先使用终验收实际完成日 + 合同质保月数，再回退项目/售后质保记录。
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.after_sales import AfterSalesWarranty
from app.models.project import Project, ProjectWarranty


def add_months(value: date, months: int) -> date:
    """按自然月推算日期，自动处理月末天数。"""
    if value is None:
        raise ValueError("质保起算日期不能为空")
    month_count = int(months or 0)
    if month_count < 0:
        raise ValueError("质保月数不能为负数")
    month_index = value.month - 1 + month_count
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def format_date_safe(value: Optional[date]) -> Optional[str]:
    """安全格式化日期，避免 str(None) == 'None'。"""
    if value is None:
        return None
    return value.isoformat()


def is_warranty_active(
    start_date: Optional[date],
    end_date: Optional[date],
    status_value: Optional[str],
    as_of: date,
) -> bool:
    if status_value not in {"ACTIVE", "EXTENDED"}:
        return False
    if not start_date or not end_date:
        return False
    return start_date <= as_of <= end_date


def resolve_acceptance_start_date(db: Session, project: Project) -> Optional[date]:
    """从终验收完成日 / 项目质保起算日 / 实际结项日解析质保起算日。"""
    if project.warranty_start_date:
        return project.warranty_start_date
    if project.actual_end_date:
        return project.actual_end_date

    try:
        from app.models.acceptance import AcceptanceOrder
    except Exception:
        return None

    final = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.project_id == project.id,
            AcceptanceOrder.acceptance_type == "FINAL",
            AcceptanceOrder.status == "COMPLETED",
            AcceptanceOrder.overall_result == "PASSED",
        )
        .order_by(AcceptanceOrder.actual_end_date.desc(), AcceptanceOrder.id.desc())
        .first()
    )
    if not final or not final.actual_end_date:
        return None
    if hasattr(final.actual_end_date, "date"):
        return final.actual_end_date.date()
    return final.actual_end_date


def compute_warranty_window(
    db: Session,
    project: Project,
    *,
    warranty_months: Optional[int] = None,
    start_override: Optional[date] = None,
) -> dict[str, Any]:
    """基于验收日 + 合同质保月数计算质保窗口。"""
    months = warranty_months
    if months is None:
        months = project.warranty_period_months or 12
    months = int(months or 12)
    if months <= 0:
        months = 12

    start = start_override or resolve_acceptance_start_date(db, project) or date.today()
    end = project.warranty_end_date
    if start_override or not end or (project.warranty_start_date and start != project.warranty_start_date):
        end = add_months(start, months)
    elif end and project.warranty_start_date and end < start:
        end = add_months(start, months)
    elif not end:
        end = add_months(start, months)

    return {
        "warranty_start": start,
        "warranty_end": end,
        "warranty_months": months,
        "source": "acceptance_or_project",
    }


def expire_outdated_warranties(db: Session, project_id: int, as_of: Optional[date] = None) -> int:
    """将已过期但仍为 ACTIVE 的售后质保标记为 EXPIRED。"""
    as_of_date = as_of or date.today()
    warranties = (
        db.query(AfterSalesWarranty)
        .filter(
            AfterSalesWarranty.project_id == project_id,
            AfterSalesWarranty.status == "ACTIVE",
        )
        .all()
    )
    expired = 0
    for warranty in warranties:
        if warranty.warranty_end and warranty.warranty_end < as_of_date:
            warranty.status = "EXPIRED"
            db.add(warranty)
            expired += 1
    return expired


def evaluate_project_warranty(
    db: Session,
    project: Project,
    planned_date: date,
) -> dict[str, Any]:
    """判定指定日期是否仍在质保期内，并返回来源。"""
    if planned_date is None:
        planned_date = date.today()

    expire_outdated_warranties(db, project.id, planned_date)

    warranty = (
        db.query(AfterSalesWarranty)
        .filter(
            AfterSalesWarranty.project_id == project.id,
            AfterSalesWarranty.status.in_(["ACTIVE", "EXTENDED"]),
            AfterSalesWarranty.warranty_start.isnot(None),
            AfterSalesWarranty.warranty_end.isnot(None),
            AfterSalesWarranty.warranty_start <= planned_date,
            AfterSalesWarranty.warranty_end >= planned_date,
        )
        .order_by(AfterSalesWarranty.warranty_end.desc(), AfterSalesWarranty.id.desc())
        .first()
    )
    if warranty:
        return {
            "is_warranty": True,
            "warranty_source": "after_sales_warranty",
            "warranty_id": warranty.id,
            "warranty_start": warranty.warranty_start,
            "warranty_end": warranty.warranty_end,
            "charge_required": False,
        }

    project_warranties = (
        db.query(ProjectWarranty)
        .filter(ProjectWarranty.project_id == project.id)
        .all()
    )
    for project_warranty in project_warranties:
        if not is_warranty_active(
            project_warranty.warranty_start_date,
            project_warranty.warranty_end_date,
            project_warranty.warranty_status,
            planned_date,
        ):
            continue
        return {
            "is_warranty": True,
            "warranty_source": "project_warranty",
            "warranty_id": project_warranty.id,
            "warranty_start": project_warranty.warranty_start_date,
            "warranty_end": project_warranty.warranty_end_date,
            "charge_required": False,
        }

    if project.warranty_start_date and project.warranty_end_date:
        in_core = is_warranty_active(
            project.warranty_start_date,
            project.warranty_end_date,
            "ACTIVE",
            planned_date,
        )
        return {
            "is_warranty": in_core,
            "warranty_source": "project_core",
            "warranty_id": None,
            "warranty_start": project.warranty_start_date,
            "warranty_end": project.warranty_end_date,
            "charge_required": not in_core,
        }

    # 无现成起止日时，尝试用验收日 + 合同月数即时推算（不写库）
    if project.warranty_period_months or resolve_acceptance_start_date(db, project):
        window = compute_warranty_window(db, project)
        in_window = window["warranty_start"] <= planned_date <= window["warranty_end"]
        return {
            "is_warranty": in_window,
            "warranty_source": "computed_acceptance",
            "warranty_id": None,
            "warranty_start": window["warranty_start"],
            "warranty_end": window["warranty_end"],
            "charge_required": not in_window,
        }

    return {
        "is_warranty": False,
        "warranty_source": "project_warranty" if project_warranties else None,
        "warranty_id": project_warranties[0].id if project_warranties else None,
        "warranty_start": None,
        "warranty_end": None,
        "charge_required": True,
    }
