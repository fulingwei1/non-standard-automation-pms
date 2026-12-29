# -*- coding: utf-8 -*-
"""客诉 / 售后工单流转辅助：故障分类映射、时间线与审计时间戳。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional, Union

from app.models.service.enums import (
    ServiceTicketProblemTypeEnum,
    ServiceTicketStatusEnum,
    normalized_service_ticket_status_value,
)

# 受理分类别名 → 标准故障分类（机械/电气/视觉/软件/客户误操作）
_PROBLEM_TYPE_ALIASES: dict[str, str] = {
    "TECHNICAL": ServiceTicketProblemTypeEnum.OTHER.value,
    "TECH": ServiceTicketProblemTypeEnum.OTHER.value,
    "SOFTWARE": ServiceTicketProblemTypeEnum.SOFTWARE.value,
    "MECHANICAL": ServiceTicketProblemTypeEnum.MECHANICAL.value,
    "ELECTRICAL": ServiceTicketProblemTypeEnum.ELECTRICAL.value,
    "VISION": ServiceTicketProblemTypeEnum.VISION.value,
    "OPERATION": ServiceTicketProblemTypeEnum.OPERATION.value,
    "CUSTOMER_MISUSE": ServiceTicketProblemTypeEnum.CUSTOMER_MISUSE.value,
    "MISUSE": ServiceTicketProblemTypeEnum.CUSTOMER_MISUSE.value,
    "OTHER": ServiceTicketProblemTypeEnum.OTHER.value,
    "机械": ServiceTicketProblemTypeEnum.MECHANICAL.value,
    "电气": ServiceTicketProblemTypeEnum.ELECTRICAL.value,
    "视觉": ServiceTicketProblemTypeEnum.VISION.value,
    "软件": ServiceTicketProblemTypeEnum.SOFTWARE.value,
    "客户误操作": ServiceTicketProblemTypeEnum.CUSTOMER_MISUSE.value,
    "操作": ServiceTicketProblemTypeEnum.OPERATION.value,
}


def normalize_fault_category(value: Optional[Union[str, Any]]) -> str:
    if value is None:
        return ServiceTicketProblemTypeEnum.OTHER.value
    if hasattr(value, "value"):
        value = value.value
    raw = str(value).strip()
    mapped = _PROBLEM_TYPE_ALIASES.get(raw) or _PROBLEM_TYPE_ALIASES.get(raw.upper())
    if mapped:
        return mapped
    valid = {item.value for item in ServiceTicketProblemTypeEnum}
    if raw.upper() in valid:
        return raw.upper()
    return ServiceTicketProblemTypeEnum.OTHER.value


def map_support_problem_type(category: Optional[str]) -> str:
    """售后支持工单创建时的分类映射。"""
    return normalize_fault_category(category)


def append_ticket_timeline(
    ticket: Any,
    *,
    event_type: str,
    user_name: str,
    description: str,
    extra: Optional[dict[str, Any]] = None,
) -> None:
    if not getattr(ticket, "timeline", None):
        ticket.timeline = []
    entry: dict[str, Any] = {
        "type": event_type,
        "timestamp": datetime.now().isoformat(),
        "user": user_name,
        "description": description,
    }
    if extra:
        entry.update(extra)
    # SQLAlchemy JSON 变更需要重新赋值以触发脏检查
    timeline = list(ticket.timeline)
    timeline.append(entry)
    ticket.timeline = timeline


def apply_ticket_audit_timestamps(
    ticket: Any,
    *,
    old_status: Optional[str],
    new_status: Optional[str],
    now: Optional[datetime] = None,
) -> None:
    """按状态写入审计时间戳（响应/解决/结案）。"""
    stamp = now or datetime.now()
    normalized_old = normalized_service_ticket_status_value(old_status)
    normalized_new = normalized_service_ticket_status_value(new_status)

    if normalized_new == ServiceTicketStatusEnum.ASSIGNED.value:
        if not getattr(ticket, "assigned_time", None):
            ticket.assigned_time = stamp
        if not getattr(ticket, "response_time", None):
            ticket.response_time = stamp

    if normalized_new == ServiceTicketStatusEnum.IN_PROGRESS.value:
        if not getattr(ticket, "response_time", None):
            ticket.response_time = stamp
        if not getattr(ticket, "assigned_time", None) and getattr(ticket, "assigned_to_id", None):
            ticket.assigned_time = stamp

    if normalized_new == ServiceTicketStatusEnum.RESOLVED.value:
        ticket.resolved_time = stamp

    if normalized_new == ServiceTicketStatusEnum.CLOSED.value:
        # 结案时间写入 timeline；resolved_time 保留首次解决时间
        if not getattr(ticket, "resolved_time", None):
            ticket.resolved_time = stamp
        append_ticket_timeline(
            ticket,
            event_type="CLOSED_AT",
            user_name="system",
            description="工单结案复盘完成",
            extra={"closed_at": stamp.isoformat(), "from_status": normalized_old},
        )
