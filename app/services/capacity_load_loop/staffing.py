# -*- coding: utf-8 -*-
"""资源借调 / 外包补位审批闭环。"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.common.date_range import get_week_range
from app.models.capacity_load_loop import (
    CapacityStaffingAudit,
    CapacityStaffingRequest,
)
from app.models.project import Project
from app.services.capacity_load_loop.constants import (
    FIELD_DISCIPLINES,
    REQUEST_EXTERNAL,
    REQUEST_INTERNAL,
    normalize_discipline,
)
from app.services.capacity_load_loop.errors import CapacityLoadError, IdempotentReplay
from app.services.capacity_load_loop.staffing_execute import (
    execute_staffing_request as _execute_staffing_request,
)


def _request_no() -> str:
    return f"ESR{datetime.utcnow().strftime('%Y%m%d%H%M%S')}{uuid4().hex[:4].upper()}"


def _to_dict(row: CapacityStaffingRequest) -> Dict[str, Any]:
    return {
        "id": row.id,
        "request_no": row.request_no,
        "idempotency_key": row.idempotency_key,
        "request_type": row.request_type,
        "status": row.status,
        "engineer_id": row.engineer_id,
        "discipline": row.discipline,
        "from_project_id": row.from_project_id,
        "to_project_id": row.to_project_id,
        "from_department_id": row.from_department_id,
        "to_department_id": row.to_department_id,
        "week_start": row.week_start.isoformat() if row.week_start else None,
        "week_end": row.week_end.isoformat() if row.week_end else None,
        "hours_per_week": float(row.hours_per_week or 0),
        "is_field_trip": bool(row.is_field_trip),
        "estimated_cost": float(row.estimated_cost) if row.estimated_cost is not None else None,
        "vendor_name": row.vendor_name,
        "reason": row.reason,
        "conflict_id": row.conflict_id,
        "approver_id": row.approver_id,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "approval_note": row.approval_note,
        "executed_at": row.executed_at.isoformat() if row.executed_at else None,
        "executed_by": row.executed_by,
        "created_by": row.created_by,
        "remark": row.remark,
    }


def _write_audit(
    db: Session,
    tenant_id: int,
    actor_id: int,
    request_id: int,
    action: str,
    token: str,
    detail: Optional[Dict[str, Any]] = None,
) -> None:
    exists = (
        db.query(CapacityStaffingAudit)
        .filter(
            CapacityStaffingAudit.tenant_id == tenant_id,
            CapacityStaffingAudit.action == action,
            CapacityStaffingAudit.request_id == request_id,
            CapacityStaffingAudit.request_token == token,
        )
        .first()
    )
    if exists:
        return
    db.add(
        CapacityStaffingAudit(
            tenant_id=tenant_id,
            action=action,
            request_id=request_id,
            request_token=token,
            actor_id=actor_id,
            detail=json.dumps(detail or {}, ensure_ascii=False),
        )
    )
    db.flush()


def _assert_project(db: Session, tenant_id: int, project_id: int) -> Project:
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise CapacityLoadError(f"项目不存在或不属于当前租户: {project_id}", 404)
    return project


def create_staffing_request(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    request_type: str,
    discipline: str,
    to_project_id: int,
    week_start: date,
    week_end: date,
    hours_per_week: float,
    reason: str,
    idempotency_key: str,
    engineer_id: Optional[int] = None,
    from_project_id: Optional[int] = None,
    from_department_id: Optional[int] = None,
    to_department_id: Optional[int] = None,
    is_field_trip: bool = False,
    estimated_cost: Optional[float] = None,
    vendor_name: Optional[str] = None,
    conflict_id: Optional[int] = None,
    auto_submit: bool = True,
) -> Dict[str, Any]:
    if request_type not in (REQUEST_INTERNAL, REQUEST_EXTERNAL):
        raise CapacityLoadError("request_type 必须是 INTERNAL_TRANSFER 或 EXTERNAL_OUTSOURCE")
    disc = normalize_discipline(discipline)
    if not disc:
        raise CapacityLoadError(f"无效专业: {discipline}")
    if week_end < week_start:
        raise CapacityLoadError("week_end 不能早于 week_start")
    if float(hours_per_week) <= 0:
        raise CapacityLoadError("hours_per_week 必须大于 0")
    if not reason or not str(reason).strip():
        raise CapacityLoadError("必须填写申请原因")

    existing = (
        db.query(CapacityStaffingRequest)
        .filter(
            CapacityStaffingRequest.tenant_id == tenant_id,
            CapacityStaffingRequest.idempotency_key == idempotency_key,
        )
        .first()
    )
    if existing:
        raise IdempotentReplay(_to_dict(existing))

    _assert_project(db, tenant_id, to_project_id)
    if from_project_id:
        _assert_project(db, tenant_id, from_project_id)

    if request_type == REQUEST_INTERNAL and not engineer_id:
        raise CapacityLoadError("内部借调必须指定工程师")
    if request_type == REQUEST_EXTERNAL and estimated_cost is None:
        raise CapacityLoadError("外部外包必须填写预计费用")

    monday, _ = get_week_range(week_start)
    _, end_sunday = get_week_range(week_end)

    field = bool(is_field_trip) or disc in FIELD_DISCIPLINES
    row = CapacityStaffingRequest(
        tenant_id=tenant_id,
        request_no=_request_no(),
        idempotency_key=idempotency_key,
        request_type=request_type,
        status="DRAFT",
        engineer_id=engineer_id,
        discipline=disc,
        from_project_id=from_project_id,
        to_project_id=to_project_id,
        from_department_id=from_department_id,
        to_department_id=to_department_id,
        week_start=monday,
        week_end=end_sunday,
        hours_per_week=Decimal(str(round(float(hours_per_week), 2))),
        is_field_trip=field,
        estimated_cost=(
            Decimal(str(round(float(estimated_cost), 2)))
            if estimated_cost is not None
            else None
        ),
        vendor_name=vendor_name,
        reason=reason.strip(),
        conflict_id=conflict_id,
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    _write_audit(
        db,
        tenant_id,
        actor_id,
        row.id,
        "CREATE",
        idempotency_key,
        {"request_type": request_type, "discipline": disc},
    )
    if auto_submit:
        return submit_staffing_request(db, tenant_id, actor_id, row.id)
    return _to_dict(row)


def submit_staffing_request(
    db: Session, tenant_id: int, actor_id: int, request_id: int
) -> Dict[str, Any]:
    row = _get_request(db, tenant_id, request_id)
    if row.status not in ("DRAFT", "REJECTED"):
        raise CapacityLoadError(f"当前状态不可提交: {row.status}")
    row.status = "PENDING"
    db.flush()
    _write_audit(
        db,
        tenant_id,
        actor_id,
        row.id,
        "SUBMIT",
        f"submit-{row.id}-{row.status}",
    )
    from app.services.capacity_load_loop.staffing_approval import (
        submit_to_approval_engine,
    )

    instance = submit_to_approval_engine(db, row, actor_id)
    payload = _to_dict(row)
    payload["approval_instance_id"] = instance.id
    return payload


def approve_staffing_request(
    db: Session,
    tenant_id: int,
    actor_id: int,
    request_id: int,
    *,
    approved: bool,
    note: Optional[str] = None,
    auto_execute: bool = True,
) -> Dict[str, Any]:
    row = _get_request(db, tenant_id, request_id)
    if row.status != "PENDING":
        raise CapacityLoadError(f"当前状态不可审批: {row.status}")
    row.approver_id = actor_id
    row.approved_at = datetime.utcnow()
    row.approval_note = note
    if approved:
        row.status = "APPROVED"
        _write_audit(
            db,
            tenant_id,
            actor_id,
            row.id,
            "APPROVE",
            f"approve-{row.id}",
            {"note": note},
        )
        db.flush()
        if auto_execute:
            return execute_staffing_request(db, tenant_id, actor_id, request_id)
        return _to_dict(row)

    row.status = "REJECTED"
    _write_audit(
        db,
        tenant_id,
        actor_id,
        row.id,
        "REJECT",
        f"reject-{row.id}",
        {"note": note},
    )
    db.flush()
    return _to_dict(row)


def execute_staffing_request(
    db: Session,
    tenant_id: int,
    actor_id: int,
    request_id: int,
    *,
    request_token: Optional[str] = None,
) -> Dict[str, Any]:
    """审批通过后回写周分配，并按最新负荷重算冲突。"""
    return _execute_staffing_request(
        db,
        tenant_id,
        actor_id,
        request_id,
        request_token=request_token,
        to_dict=_to_dict,
        write_audit=_write_audit,
        get_request=_get_request,
    )


def list_staffing_requests(
    db: Session,
    tenant_id: int,
    *,
    status: Optional[str] = None,
    request_type: Optional[str] = None,
    offset: int = 0,
    limit: int = 50,
) -> Dict[str, Any]:
    q = db.query(CapacityStaffingRequest).filter(
        CapacityStaffingRequest.tenant_id == tenant_id
    )
    if status:
        q = q.filter(CapacityStaffingRequest.status == status)
    if request_type:
        q = q.filter(CapacityStaffingRequest.request_type == request_type)
    total = q.count()
    rows = (
        q.order_by(CapacityStaffingRequest.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "items": [_to_dict(r) for r in rows]}


def get_staffing_request(
    db: Session, tenant_id: int, request_id: int
) -> Dict[str, Any]:
    return _to_dict(_get_request(db, tenant_id, request_id))


def _get_request(
    db: Session, tenant_id: int, request_id: int
) -> CapacityStaffingRequest:
    row = (
        db.query(CapacityStaffingRequest)
        .filter(
            CapacityStaffingRequest.tenant_id == tenant_id,
            CapacityStaffingRequest.id == request_id,
        )
        .first()
    )
    if not row:
        raise CapacityLoadError("申请不存在", 404)
    return row
