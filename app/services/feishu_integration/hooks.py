# -*- coding: utf-8 -*-
"""飞书触发钩子：未启用/未配置时静默跳过，绝不阻塞主业务。"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.services.feishu_integration.constants import (
    SCENARIO_ACCEPTANCE_PAYMENT,
    SCENARIO_APPROVAL_TODO,
    SCENARIO_IPO_CONTROL,
    SCENARIO_PROJECT_OVERDUE,
)
from app.services.feishu_integration.sender import FeishuSenderService

logger = logging.getLogger(__name__)


def _safe_send(
    db: Session,
    tenant_id: Optional[int],
    scenario: str,
    context: Dict[str, Any],
    **kwargs,
) -> Dict[str, Any]:
    try:
        return FeishuSenderService(db).send_scenario(
            tenant_id, scenario, context, **kwargs
        )
    except Exception as exc:  # noqa: BLE001 - 钩子永不抛出
        logger.warning("飞书钩子静默跳过: scenario=%s err=%s", scenario, exc)
        return {"success": False, "skipped": True, "reason": "hook_error", "error": str(exc)}


def notify_approval_todo(
    db: Session,
    tenant_id: Optional[int],
    *,
    title: str,
    content: str,
    instance_id: Optional[Any] = None,
    task_id: Optional[Any] = None,
    applicant: Optional[str] = None,
    link_url: Optional[str] = None,
    triggered_by: Optional[int] = None,
) -> Dict[str, Any]:
    """审批待办钩子。"""
    return _safe_send(
        db,
        tenant_id,
        SCENARIO_APPROVAL_TODO,
        {
            "title": title,
            "content": content,
            "instance_id": instance_id,
            "task_id": task_id,
            "applicant": applicant,
            "link_url": link_url
            or (f"/approvals/{instance_id}" if instance_id else None),
        },
        triggered_by=triggered_by,
        source_type="approval",
        source_id=instance_id,
    )


def notify_project_overdue(
    db: Session,
    tenant_id: Optional[int],
    *,
    project_code: Optional[str] = None,
    project_name: Optional[str] = None,
    stage: Optional[str] = None,
    days_overdue: Optional[Any] = None,
    owner: Optional[str] = None,
    project_id: Optional[Any] = None,
    content: Optional[str] = None,
    link_url: Optional[str] = None,
    triggered_by: Optional[int] = None,
) -> Dict[str, Any]:
    """项目超期预警钩子。"""
    return _safe_send(
        db,
        tenant_id,
        SCENARIO_PROJECT_OVERDUE,
        {
            "project_code": project_code,
            "project_name": project_name,
            "stage": stage,
            "days_overdue": days_overdue,
            "owner": owner,
            "content": content,
            "link_url": link_url
            or (f"/projects/{project_id}" if project_id else None),
        },
        triggered_by=triggered_by,
        source_type="project_alert",
        source_id=project_id,
    )


def notify_acceptance_payment(
    db: Session,
    tenant_id: Optional[int],
    *,
    project_code: Optional[str] = None,
    project_name: Optional[str] = None,
    acceptance_type: Optional[str] = None,
    amount: Optional[Any] = None,
    due_date: Optional[str] = None,
    customer: Optional[str] = None,
    content: Optional[str] = None,
    link_url: Optional[str] = None,
    source_id: Optional[Any] = None,
    triggered_by: Optional[int] = None,
) -> Dict[str, Any]:
    """终验/尾款催办钩子。"""
    return _safe_send(
        db,
        tenant_id,
        SCENARIO_ACCEPTANCE_PAYMENT,
        {
            "project_code": project_code,
            "project_name": project_name,
            "acceptance_type": acceptance_type,
            "amount": amount,
            "due_date": due_date,
            "customer": customer,
            "content": content,
            "link_url": link_url,
        },
        triggered_by=triggered_by,
        source_type="acceptance_payment",
        source_id=source_id,
    )


def notify_ipo_control(
    db: Session,
    tenant_id: Optional[int],
    *,
    control_code: Optional[str] = None,
    module: Optional[str] = None,
    message: Optional[str] = None,
    actor: Optional[str] = None,
    link_url: Optional[str] = None,
    triggered_by: Optional[int] = None,
) -> Dict[str, Any]:
    """IPO 内控拦截提醒钩子。"""
    return _safe_send(
        db,
        tenant_id,
        SCENARIO_IPO_CONTROL,
        {
            "control_code": control_code,
            "module": module,
            "message": message,
            "actor": actor,
            "link_url": link_url,
        },
        triggered_by=triggered_by,
        source_type="ipo_control",
        source_id=control_code,
    )
