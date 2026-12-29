# -*- coding: utf-8 -*-
"""现场调试序列化。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional


def _dt(value: Any) -> Optional[str]:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return None if value is None else str(value)


def _dec(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def serialize_checklist_item(item) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "item_code": item.item_code,
        "item_name": item.item_name,
        "item_group": item.item_group,
        "result_status": item.result_status,
        "photo_urls": item.photo_urls,
        "signed_by": item.signed_by,
        "signed_at": _dt(item.signed_at),
        "is_signed": bool(item.is_signed),
        "remark": item.remark,
        "sort_order": item.sort_order or 0,
        "checked_by": item.checked_by,
        "checked_at": _dt(item.checked_at),
    }


def serialize_issue(issue) -> dict[str, Any]:
    return {
        "id": issue.id,
        "task_id": issue.task_id,
        "title": issue.title,
        "description": issue.description,
        "category": issue.category,
        "responsible_dept": issue.responsible_dept,
        "photo_url": issue.photo_url,
        "attachment_urls": issue.attachment_urls,
        "severity": issue.severity,
        "status": issue.status,
        "reported_by": issue.reported_by,
        "reported_at": _dt(issue.reported_at),
        "resolved_at": _dt(issue.resolved_at),
        "resolution_note": issue.resolution_note,
        "root_cause": issue.root_cause,
        "solution": issue.solution,
        "machine_model": issue.machine_model,
        "module_tag": issue.module_tag,
        "ecn_id": issue.ecn_id,
        "ecn_no": issue.ecn_no,
        "knowledge_entry_id": issue.knowledge_entry_id,
    }


def serialize_expense(row) -> dict[str, Any]:
    return {
        "id": row.id,
        "task_id": row.task_id,
        "project_id": row.project_id,
        "expense_date": _dt(row.expense_date),
        "labor_hours": _dec(row.labor_hours),
        "travel_transport": _dec(row.travel_transport),
        "travel_lodging": _dec(row.travel_lodging),
        "travel_allowance": _dec(row.travel_allowance),
        "travel_other": _dec(row.travel_other),
        "total_travel_amount": _dec(row.total_travel_amount),
        "labor_cost_amount": _dec(row.labor_cost_amount),
        "remark": row.remark,
        "created_by": row.created_by,
        "project_cost_id": row.project_cost_id,
        "period_expense_routed": bool(row.period_expense_routed),
    }


def serialize_confirmation(row) -> dict[str, Any]:
    return {
        "id": row.id,
        "confirmation_no": row.confirmation_no,
        "task_id": row.task_id,
        "project_id": row.project_id,
        "phase": row.phase,
        "signer_name": row.signer_name,
        "signed_at": _dt(row.signed_at),
        "signature_image": row.signature_image,
        "site_photo_urls": row.site_photo_urls,
        "signature_digest": row.signature_digest,
        "remark": row.remark,
        "acceptance_order_id": row.acceptance_order_id,
        "linked_to_final_check": bool(row.linked_to_final_check),
    }


def serialize_knowledge(row) -> dict[str, Any]:
    return {
        "id": row.id,
        "entry_no": row.entry_no,
        "title": row.title,
        "symptom": row.symptom,
        "root_cause": row.root_cause,
        "solution": row.solution,
        "category": row.category,
        "machine_model": row.machine_model,
        "module_tag": row.module_tag,
        "source_issue_id": row.source_issue_id,
        "source_task_id": row.source_task_id,
        "source_project_id": row.source_project_id,
        "tags": row.tags,
        "created_at": _dt(row.created_at),
    }


def serialize_task(task, *, with_details: bool = False, budget: Optional[dict] = None) -> dict[str, Any]:
    data = {
        "id": task.id,
        "tenant_id": task.tenant_id,
        "task_no": task.task_no,
        "customer_name": task.customer_name,
        "project_name": task.project_name,
        "project_id": task.project_id,
        "machine_id": task.machine_id,
        "phase": task.phase or "SAT",
        "address": task.address,
        "status": task.status,
        "assigned_to": task.assigned_to,
        "assigned_user_id": task.assigned_user_id,
        "scheduled_date": _dt(task.scheduled_date),
        "progress": task.progress or 0,
        "progress_note": task.progress_note,
        "completion_signature": task.completion_signature,
        "completion_time": _dt(task.completion_time),
        "labor_budget_hours": _dec(task.labor_budget_hours),
        "travel_budget_amount": _dec(task.travel_budget_amount),
        "created_at": _dt(task.created_at),
        "updated_at": _dt(task.updated_at),
    }
    if budget is not None:
        data["budget_summary"] = budget
    if with_details:
        data["checklist_items"] = [
            serialize_checklist_item(i)
            for i in sorted(task.checklist_items or [], key=lambda x: x.sort_order or 0)
        ]
        data["issues"] = [serialize_issue(i) for i in (task.issues or [])]
        data["time_expenses"] = [serialize_expense(i) for i in (task.time_expenses or [])]
        data["confirmations"] = [
            serialize_confirmation(i) for i in (task.confirmations or [])
        ]
    return data
