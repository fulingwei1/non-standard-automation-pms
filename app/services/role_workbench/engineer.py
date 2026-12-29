# -*- coding: utf-8 -*-
"""工程师工作台：待办收件箱与工时草稿。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.task_center import TaskUnified
from app.models.technical_review import TechnicalReview
from app.models.timesheet import Timesheet
from app.models.user import User
from app.modules.ecn.models.core import Ecn
from app.services.role_workbench.helpers import (
    apply_tenant,
    tenant_id_of,
    to_date_str,
    to_number,
)

REJECTED_CONCLUSIONS = ("reject", "REJECT", "rejected")
RETURNED_STATUSES = (
    "returned",
    "RETURNED",
    "rejected",
    "REJECTED",
    "reject",
    "REJECT",
)
PENDING_ECN_STATUSES = ("PENDING_REVIEW", "PENDING_APPROVAL")
STALE_LINK = "/finance/inventory-aging-impairment"


def _parse_work_date(value: Optional[Any]) -> date:
    """解析报工日期，缺省为当天。"""
    if value is None or value == "":
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _timesheet_item(row: Timesheet) -> Dict[str, Any]:
    """工时草稿的轻量返回结构。"""
    return {
        "id": row.id,
        "project_id": row.project_id,
        "rd_project_id": row.rd_project_id,
        "task_id": row.task_id,
        "hours": to_number(row.hours),
        "work_date": to_date_str(row.work_date),
        "work_content": row.work_content,
        "status": row.status,
        "link": "/timesheet",
    }


def _dup_key(row: Timesheet) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    """同一天去重键：项目 / 研发项目 / 任务。"""
    return (row.project_id, row.rd_project_id, row.task_id)


def _new_draft(
    user: User,
    *,
    work_date: date,
    hours: Any,
    project_id: Optional[int] = None,
    rd_project_id: Optional[int] = None,
    task_id: Optional[int] = None,
    task_name: Optional[str] = None,
    project_code: Optional[str] = None,
    project_name: Optional[str] = None,
    work_content: Optional[str] = None,
    overtime_type: Optional[str] = None,
) -> Timesheet:
    """构造一条 DRAFT 工时记录。"""
    return Timesheet(
        tenant_id=tenant_id_of(user),
        timesheet_no="TS-" + uuid4().hex,
        user_id=user.id,
        user_name=user.real_name or user.username,
        department_id=user.department_id,
        project_id=project_id,
        rd_project_id=rd_project_id,
        project_code=project_code,
        project_name=project_name,
        task_id=task_id,
        task_name=task_name,
        work_date=work_date,
        hours=Decimal(str(hours)),
        overtime_type=overtime_type or "NORMAL",
        work_content=work_content,
        status="DRAFT",
        created_by=user.id,
    )


def _rejected_reviews(db: Session, user: User, limit: int) -> List[Dict[str, Any]]:
    """被驳回或退回的技术评审。"""
    query = db.query(TechnicalReview).filter(
        or_(
            TechnicalReview.conclusion.in_(REJECTED_CONCLUSIONS),
            TechnicalReview.status.in_(RETURNED_STATUSES),
        )
    )
    rows = (
        apply_tenant(query, TechnicalReview, tenant_id_of(user))
        .order_by(TechnicalReview.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": row.id,
            "review_no": row.review_no,
            "review_name": row.review_name,
            "project_id": row.project_id,
            "status": row.status,
            "conclusion": row.conclusion,
            "link": f"/technical-reviews/{row.id}",
        }
        for row in rows
    ]


def _pending_ecns(db: Session, user: User, limit: int) -> List[Dict[str, Any]]:
    """待审核 / 待审批的 ECN。"""
    query = db.query(Ecn).filter(
        or_(
            Ecn.status.in_(PENDING_ECN_STATUSES),
            Ecn.approval_status == "PENDING",
        )
    )
    rows = (
        apply_tenant(query, Ecn, tenant_id_of(user))
        .order_by(Ecn.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": row.id,
            "ecn_no": row.ecn_no,
            "ecn_title": row.ecn_title,
            "project_id": row.project_id,
            "status": row.status,
            "approval_status": row.approval_status,
            "link": f"/ecn/{row.id}",
        }
        for row in rows
    ]


def _stale_from_items(db: Session, user: User, limit: int) -> List[Dict[str, Any]]:
    """从呆滞料清单读取可复用建议。"""
    from app.models.inventory_aging_impairment import InvStaleItem

    query = db.query(InvStaleItem)
    if hasattr(InvStaleItem, "is_stale"):
        query = query.filter(InvStaleItem.is_stale.is_(True))
    else:
        query = query.filter(InvStaleItem.status.in_(["OPEN", "IN_PROGRESS"]))
    rows = (
        apply_tenant(query, InvStaleItem, tenant_id_of(user))
        .order_by(InvStaleItem.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": row.id,
            "material_code": row.material_code,
            "material_name": row.material_name,
            "link": STALE_LINK,
        }
        for row in rows
    ]


def _stale_from_aging_lines(
    db: Session, user: User, limit: int
) -> List[Dict[str, Any]]:
    """回退到底稿明细中的呆滞行。"""
    from app.models.inventory_aging_impairment import InvAgingLine

    query = db.query(InvAgingLine).filter(InvAgingLine.is_stale.is_(True))
    rows = (
        apply_tenant(query, InvAgingLine, tenant_id_of(user))
        .order_by(InvAgingLine.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": row.id,
            "material_code": row.material_code,
            "material_name": row.material_name,
            "link": STALE_LINK,
        }
        for row in rows
    ]


def _stale_reuse(db: Session, user: User, limit: int) -> List[Dict[str, Any]]:
    """呆滞复用建议，表缺失时返回空列表。"""
    try:
        items = _stale_from_items(db, user, limit)
        if items:
            return items
    except Exception:
        items = []
    try:
        return _stale_from_aging_lines(db, user, limit)
    except Exception:
        return items


def get_engineer_inbox(db: Session, user: User, limit: int = 20) -> Dict[str, Any]:
    """工程师收件箱：驳回评审、待批 ECN、呆滞复用建议。"""
    size = max(1, min(int(limit or 20), 100))
    reviews: List[Dict[str, Any]] = []
    ecns: List[Dict[str, Any]] = []
    try:
        reviews = _rejected_reviews(db, user, size)
    except Exception:
        reviews = []
    try:
        ecns = _pending_ecns(db, user, size)
    except Exception:
        ecns = []
    stale = _stale_reuse(db, user, size)
    return {
        "rejected_technical_reviews": reviews,
        "pending_ecn_approvals": ecns,
        "stagnant_reuse_suggestions": stale,
        "links": {
            "technical_reviews": "/technical-reviews",
            "ecn": "/change-management/ecn",
            "inventory_aging": STALE_LINK,
            "timesheet": "/timesheet",
        },
    }


def copy_yesterday_timesheet(db: Session, user: User) -> Dict[str, Any]:
    """将昨日工时复制为今日草稿，跳过同项目/任务重复项。"""
    today = date.today()
    yesterday = today - timedelta(days=1)
    tenant_id = tenant_id_of(user)
    src_query = db.query(Timesheet).filter(
        Timesheet.user_id == user.id,
        Timesheet.work_date == yesterday,
    )
    sources = apply_tenant(src_query, Timesheet, tenant_id).all()
    today_query = db.query(Timesheet).filter(
        Timesheet.user_id == user.id,
        Timesheet.work_date == today,
    )
    existing = {_dup_key(row) for row in apply_tenant(today_query, Timesheet, tenant_id)}
    copied_rows: List[Timesheet] = []
    skipped = 0
    for src in sources:
        key = _dup_key(src)
        if key in existing:
            skipped += 1
            continue
        draft = _new_draft(
            user,
            work_date=today,
            hours=src.hours,
            project_id=src.project_id,
            rd_project_id=src.rd_project_id,
            task_id=src.task_id,
            task_name=src.task_name,
            project_code=src.project_code,
            project_name=src.project_name,
            work_content=src.work_content,
            overtime_type=src.overtime_type,
        )
        db.add(draft)
        copied_rows.append(draft)
        existing.add(key)
    db.commit()
    for row in copied_rows:
        db.refresh(row)
    return {
        "copied": len(copied_rows),
        "skipped": skipped,
        "items": [_timesheet_item(row) for row in copied_rows],
    }


def _load_assignee_task(db: Session, user: User, task_id: int) -> TaskUnified:
    """加载任务并校验执行人为当前用户。"""
    query = db.query(TaskUnified).filter(TaskUnified.id == task_id)
    task = apply_tenant(query, TaskUnified, tenant_id_of(user)).first()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.assignee_id != user.id:
        raise HTTPException(status_code=403, detail="只能为自己的任务报工")
    return task


def report_hours_from_task(
    db: Session,
    user: User,
    task_id: int,
    hours: Any,
    work_date: Optional[Any] = None,
    work_content: Optional[str] = None,
) -> Dict[str, Any]:
    """按任务生成一条今日（或指定日）DRAFT 工时。"""
    if hours is None or Decimal(str(hours)) <= 0:
        raise HTTPException(status_code=422, detail="工时必须大于 0")
    task = _load_assignee_task(db, user, task_id)
    day = _parse_work_date(work_date)
    draft = _new_draft(
        user,
        work_date=day,
        hours=hours,
        project_id=task.project_id,
        task_id=task.id,
        task_name=task.title,
        project_code=task.project_code,
        project_name=task.project_name,
        work_content=work_content or task.title,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return _timesheet_item(draft)
