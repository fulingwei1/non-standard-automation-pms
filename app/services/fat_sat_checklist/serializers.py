# -*- coding: utf-8 -*-
"""FAT/SAT 点检 ORM → dict 序列化。"""

from typing import Any, Optional


def _dt(value: Any) -> Optional[str]:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def serialize_template_item(item) -> dict:
    return {
        "id": item.id,
        "template_id": item.template_id,
        "item_code": item.item_code,
        "item_name": item.item_name,
        "item_group": item.item_group,
        "standard_value": item.standard_value,
        "check_method": item.check_method,
        "acceptance_criteria": item.acceptance_criteria,
        "unit": item.unit,
        "is_blocker": bool(item.is_blocker),
        "sort_order": item.sort_order,
    }


def serialize_template(template) -> dict:
    items = sorted(template.items or [], key=lambda x: (x.sort_order, x.id))
    return {
        "id": template.id,
        "template_code": template.template_code,
        "template_name": template.template_name,
        "checklist_type": template.checklist_type,
        "equipment_type": template.equipment_type,
        "version": template.version,
        "description": template.description,
        "is_active": bool(template.is_active),
        "items": [serialize_template_item(i) for i in items],
    }


def serialize_result(result) -> dict:
    return {
        "id": result.id,
        "run_id": result.run_id,
        "item_code": result.item_code,
        "item_name": result.item_name,
        "item_group": result.item_group,
        "standard_value": result.standard_value,
        "actual_value": result.actual_value,
        "unit": result.unit,
        "result_status": result.result_status,
        "is_blocker": bool(result.is_blocker),
        "photo_urls": result.photo_urls,
        "checked_by": result.checked_by,
        "checked_at": _dt(result.checked_at),
        "remark": result.remark,
        "sort_order": result.sort_order,
    }


def serialize_run(run, *, with_results: bool = True) -> dict:
    data = {
        "id": run.id,
        "run_no": run.run_no,
        "project_id": run.project_id,
        "machine_id": run.machine_id,
        "template_id": run.template_id,
        "checklist_type": run.checklist_type,
        "equipment_type": run.equipment_type,
        "status": run.status,
        "planned_date": _dt(run.planned_date),
        "started_at": _dt(run.started_at),
        "completed_at": _dt(run.completed_at),
        "remark": run.remark,
    }
    if with_results:
        results = sorted(run.results or [], key=lambda x: (x.sort_order, x.id))
        data["results"] = [serialize_result(r) for r in results]
    return data


def serialize_defect(defect) -> dict:
    return {
        "id": defect.id,
        "defect_no": defect.defect_no,
        "run_id": defect.run_id,
        "result_id": defect.result_id,
        "title": defect.title,
        "description": defect.description,
        "is_blocker": bool(defect.is_blocker),
        "status": defect.status,
        "assignee_id": defect.assignee_id,
        "due_date": _dt(defect.due_date),
        "closed_at": _dt(defect.closed_at),
        "recheck_conclusion": defect.recheck_conclusion,
        "rechecked_by": defect.rechecked_by,
    }


def serialize_release(release) -> dict:
    return {
        "id": release.id,
        "release_no": release.release_no,
        "run_id": release.run_id,
        "checklist_type": release.checklist_type,
        "status": release.status,
        "internal_signer_id": release.internal_signer_id,
        "internal_signed_at": _dt(release.internal_signed_at),
        "internal_signature_digest": release.internal_signature_digest,
        "customer_signer_name": release.customer_signer_name,
        "customer_signed_at": _dt(release.customer_signed_at),
        "customer_signature_digest": release.customer_signature_digest,
        "released_at": _dt(release.released_at),
    }
