# -*- coding: utf-8 -*-
"""项目终验状态判定与硬拦截（统一口径）。

复用成本补录既有规则：终验单 COMPLETED+PASSED，或项目已进入 S9。
售后/质保维修工单、带特批/返工审批单号的领料可走例外通道。
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.project import Project

# 允许在终验后新建的工单类型（售后/质保维修）
AFTER_SALES_TASK_TYPES = frozenset(
    {
        "AFTER_SALES",
        "WARRANTY_REPAIR",
        "WARRANTY",
        "AFTER_SALES_REPAIR",
    }
)

# 领料例外类型
REQUISITION_EXCEPTION_TYPES = frozenset(
    {
        "AFTER_SALES",
        "SPECIAL_APPROVAL",
        "REWORK",
    }
)

FINAL_BLOCK_MESSAGE = (
    "项目已终验，禁止继续新建常规工单或领料发料；"
    "如需售后/质保维修请使用售后工单类型并填写例外原因，"
    "或提供特批/返工审批单号"
)


def is_project_finally_accepted(db: Session, project: Project) -> bool:
    """判定项目是否已完成终验（或已进入 S9）。"""
    if project is None:
        return False
    if getattr(project, "stage", None) == "S9":
        return True
    final = (
        db.query(AcceptanceOrder.id)
        .filter(
            AcceptanceOrder.project_id == project.id,
            AcceptanceOrder.acceptance_type == "FINAL",
            AcceptanceOrder.overall_result == "PASSED",
            AcceptanceOrder.status.in_(("COMPLETED", "PENDING_SIGN")),
        )
        .first()
    )
    return final is not None


def is_project_id_finally_accepted(db: Session, project_id: Optional[int]) -> bool:
    """按项目 ID 判定终验状态。"""
    if not project_id:
        return False
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return False
    return is_project_finally_accepted(db, project)


def is_after_sales_work_order(
    *,
    task_type: Optional[str] = None,
    special_approval_no: Optional[str] = None,
    exception_reason: Optional[str] = None,
) -> bool:
    """是否为终验后允许的售后/质保维修或特批工单。"""
    normalized_type = (task_type or "").strip().upper()
    if normalized_type in AFTER_SALES_TASK_TYPES and (exception_reason or "").strip():
        return True
    if (special_approval_no or "").strip() and (exception_reason or "").strip():
        return True
    return False


def is_exception_material_requisition(
    *,
    exception_type: Optional[str] = None,
    special_approval_no: Optional[str] = None,
    exception_reason: Optional[str] = None,
) -> bool:
    """是否为终验后允许的售后/特批/返工领料。"""
    reason = (exception_reason or "").strip()
    if not reason:
        return False
    normalized = (exception_type or "").strip().upper()
    if normalized in REQUISITION_EXCEPTION_TYPES:
        if normalized == "AFTER_SALES":
            return True
        return bool((special_approval_no or "").strip())
    # 未显式声明类型时，有特批单号 + 原因也可放行
    return bool((special_approval_no or "").strip())


def assert_can_create_work_order(
    db: Session,
    project: Optional[Project],
    *,
    task_type: Optional[str] = None,
    special_approval_no: Optional[str] = None,
    exception_reason: Optional[str] = None,
) -> None:
    """新建生产工单终验硬拦截。"""
    if project is None or not is_project_finally_accepted(db, project):
        return
    if is_after_sales_work_order(
        task_type=task_type,
        special_approval_no=special_approval_no,
        exception_reason=exception_reason,
    ):
        return
    raise HTTPException(status_code=409, detail=FINAL_BLOCK_MESSAGE)


def assert_can_create_or_issue_requisition(
    db: Session,
    project: Optional[Project],
    *,
    exception_type: Optional[str] = None,
    special_approval_no: Optional[str] = None,
    exception_reason: Optional[str] = None,
) -> None:
    """新建/发料领料终验硬拦截。"""
    if project is None or not is_project_finally_accepted(db, project):
        return
    if is_exception_material_requisition(
        exception_type=exception_type,
        special_approval_no=special_approval_no,
        exception_reason=exception_reason,
    ):
        return
    raise HTTPException(status_code=409, detail=FINAL_BLOCK_MESSAGE)


def assert_can_issue_inventory(
    db: Session,
    project_id: Optional[int],
    *,
    special_approval_no: Optional[str] = None,
    exception_reason: Optional[str] = None,
    exception_type: Optional[str] = None,
) -> None:
    """库存直接发料终验硬拦截。"""
    if not project_id:
        return
    project = db.query(Project).filter(Project.id == project_id).first()
    assert_can_create_or_issue_requisition(
        db,
        project,
        exception_type=exception_type,
        special_approval_no=special_approval_no,
        exception_reason=exception_reason,
    )


def resolve_project(db: Session, project_id: Optional[int]) -> Optional[Project]:
    """按 ID 加载项目，不存在时返回 None。"""
    if not project_id:
        return None
    return db.query(Project).filter(Project.id == project_id).first()


def exception_fields_from_mapping(data: Any) -> dict[str, Optional[str]]:
    """从请求体/映射中提取例外通道字段。"""
    if data is None:
        return {
            "exception_type": None,
            "special_approval_no": None,
            "exception_reason": None,
        }
    getter = data.get if isinstance(data, dict) else lambda k, d=None: getattr(data, k, d)
    return {
        "exception_type": getter("exception_type") or None,
        "special_approval_no": getter("special_approval_no") or None,
        "exception_reason": getter("exception_reason") or None,
    }
