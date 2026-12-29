# -*- coding: utf-8 -*-
"""岗位/职级/人员标准人工费率解析。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.organization import EmployeeOrgAssignment
from app.models.timesheet_cost_rd_bridge import LaborBurdenRate
from app.models.user import User

from .money import factor, money


def _active_on(row: LaborBurdenRate, work_date: date) -> bool:
    if not row.is_active:
        return False
    if row.effective_from and row.effective_from > work_date:
        return False
    if row.effective_to and row.effective_to < work_date:
        return False
    return True


def _pick(rows: List[LaborBurdenRate], work_date: date) -> Optional[LaborBurdenRate]:
    matched = [r for r in rows if _active_on(r, work_date)]
    if not matched:
        return None
    matched.sort(key=lambda r: (r.effective_from or date.min, r.id), reverse=True)
    return matched[0]


def _assignment(db: Session, tenant_id: int, user_id: int, work_date: date):
    """经 User.employee_id 关联岗位/职级分配。"""
    staff = db.query(User).filter(User.id == user_id, User.tenant_id == tenant_id).first()
    if not staff or not staff.employee_id:
        return None
    rows = (
        db.query(EmployeeOrgAssignment)
        .filter(
            EmployeeOrgAssignment.employee_id == staff.employee_id,
            EmployeeOrgAssignment.is_active.is_(True),
        )
        .order_by(EmployeeOrgAssignment.is_primary.desc(), EmployeeOrgAssignment.id.desc())
        .all()
    )
    for row in rows:
        if row.tenant_id is not None and row.tenant_id != tenant_id:
            continue
        if row.start_date and row.start_date > work_date:
            continue
        if row.end_date and row.end_date < work_date:
            continue
        return row
    return None


def resolve_burden_rate(
    db: Session, tenant_id: int, user_id: int, work_date: date
) -> Tuple[Decimal, Decimal, str]:
    """优先级：USER > POSITION > JOB_LEVEL > DEFAULT。"""
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文，无法解析人工费率")
    staff = db.query(User).filter(User.id == user_id).first()
    if not staff or staff.tenant_id != tenant_id:
        raise HTTPException(409, "员工与租户不一致，禁止串项计费")

    base = (
        db.query(LaborBurdenRate)
        .filter(LaborBurdenRate.tenant_id == tenant_id, LaborBurdenRate.is_active.is_(True))
        .all()
    )
    by_user = [r for r in base if r.scope_type == "USER" and r.user_id == user_id]
    hit = _pick(by_user, work_date)
    if hit:
        return money(hit.base_hourly_rate), factor(hit.burden_factor), "USER"

    assign = _assignment(db, tenant_id, user_id, work_date)
    if assign and assign.position_id:
        by_pos = [
            r
            for r in base
            if r.scope_type == "POSITION" and r.position_id == assign.position_id
        ]
        hit = _pick(by_pos, work_date)
        if hit:
            return money(hit.base_hourly_rate), factor(hit.burden_factor), "POSITION"
    if assign and assign.job_level_id:
        by_lvl = [
            r
            for r in base
            if r.scope_type == "JOB_LEVEL" and r.job_level_id == assign.job_level_id
        ]
        hit = _pick(by_lvl, work_date)
        if hit:
            return money(hit.base_hourly_rate), factor(hit.burden_factor), "JOB_LEVEL"

    by_def = [r for r in base if r.scope_type == "DEFAULT"]
    hit = _pick(by_def, work_date)
    if hit:
        return money(hit.base_hourly_rate), factor(hit.burden_factor), "DEFAULT"
    raise HTTPException(422, "未配置生效期内的标准人工费率")


def _validate_scope(payload: Dict[str, Any]) -> None:
    scope = payload["scope_type"]
    if scope not in ("USER", "POSITION", "JOB_LEVEL", "DEFAULT"):
        raise HTTPException(422, "scope_type 无效")
    if scope == "USER" and not payload.get("user_id"):
        raise HTTPException(422, "USER 费率必须指定 user_id")
    if scope == "POSITION" and not payload.get("position_id"):
        raise HTTPException(422, "POSITION 费率必须指定 position_id")
    if scope == "JOB_LEVEL" and not payload.get("job_level_id"):
        raise HTTPException(422, "JOB_LEVEL 费率必须指定 job_level_id")
    if money(payload["base_hourly_rate"]) <= 0:
        raise HTTPException(422, "基本时薪必须大于 0")
    if factor(payload.get("burden_factor", 1)) <= 0:
        raise HTTPException(422, "负担系数必须大于 0")


def upsert_burden_rate(
    db: Session, tenant_id: int, payload: Dict[str, Any], actor_id: int
) -> LaborBurdenRate:
    """新增或更新标准人工费率。"""
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    _validate_scope(payload)
    rate_id = payload.get("id")
    if rate_id:
        row = (
            db.query(LaborBurdenRate)
            .filter(LaborBurdenRate.id == rate_id, LaborBurdenRate.tenant_id == tenant_id)
            .first()
        )
        if not row:
            raise HTTPException(404, "费率配置不存在")
    else:
        row = LaborBurdenRate(tenant_id=tenant_id, created_by=actor_id)
        db.add(row)

    row.scope_type = payload["scope_type"]
    row.user_id = payload.get("user_id") if row.scope_type == "USER" else None
    row.position_id = payload.get("position_id") if row.scope_type == "POSITION" else None
    row.job_level_id = (
        payload.get("job_level_id") if row.scope_type == "JOB_LEVEL" else None
    )
    row.base_hourly_rate = money(payload["base_hourly_rate"])
    row.burden_factor = factor(payload.get("burden_factor", 1))
    row.effective_from = payload["effective_from"]
    row.effective_to = payload.get("effective_to")
    row.is_active = bool(payload.get("is_active", True))
    row.remark = payload.get("remark")
    db.flush()
    return row


def list_burden_rates(
    db: Session, tenant_id: int, scope_type: Optional[str] = None
) -> List[LaborBurdenRate]:
    if not tenant_id:
        raise HTTPException(400, "缺少租户上下文")
    q = db.query(LaborBurdenRate).filter(LaborBurdenRate.tenant_id == tenant_id)
    if scope_type:
        q = q.filter(LaborBurdenRate.scope_type == scope_type)
    return q.order_by(LaborBurdenRate.id.desc()).all()
