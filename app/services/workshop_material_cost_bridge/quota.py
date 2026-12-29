"""BOM 限额与净领用量核算。"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Optional, Tuple
from sqlalchemy import cast, String
from sqlalchemy.orm import Session
from app.models.workshop_material_cost_bridge import (
    WmcBomQuota,
    WmcIssue,
    WmcIssueLine,
    WmcReturn,
    WmcReturnLine,
)
from .constants import ISSUE_ISSUED, RETURN_RETURNED
from .readiness import audit

Q4 = Decimal("0.0001")
Q2 = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Q2, rounding=ROUND_HALF_UP)


def qty(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Q4, rounding=ROUND_HALF_UP)


def require_tenant(user) -> int:
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        raise ValueError("当前用户缺少租户上下文")
    return int(tid)


def upsert_quotas(db: Session, user, payload) -> list:
    tid = require_tenant(user)
    rows = []
    for line in payload.lines:
        existing = (
            db.query(WmcBomQuota)
            .filter_by(
                tenant_id=tid,
                project_id=payload.project_id,
                work_order_id=payload.work_order_id,
                material_id=line.material_id,
            )
            .first()
        )
        if existing:
            existing.material_code = line.material_code
            existing.material_name = line.material_name or existing.material_name
            existing.planned_qty = qty(line.planned_qty)
            existing.unit = line.unit
            existing.standard_unit_price = qty(line.standard_unit_price)
            existing.bom_header_id = line.bom_header_id
            existing.bom_item_id = line.bom_item_id
            existing.loss_rate_limit = qty(line.loss_rate_limit)
            existing.machine_id = payload.machine_id
            existing.is_active = True
            rows.append(existing)
        else:
            row = WmcBomQuota(
                tenant_id=tid,
                project_id=payload.project_id,
                work_order_id=payload.work_order_id,
                machine_id=payload.machine_id,
                material_id=line.material_id,
                material_code=line.material_code,
                material_name=line.material_name or "",
                planned_qty=qty(line.planned_qty),
                unit=line.unit,
                standard_unit_price=qty(line.standard_unit_price),
                bom_header_id=line.bom_header_id,
                bom_item_id=line.bom_item_id,
                loss_rate_limit=qty(line.loss_rate_limit),
                is_active=True,
            )
            db.add(row)
            rows.append(row)
    db.flush()
    audit(
        db,
        tid,
        user.id,
        "UPSERT_QUOTA",
        "WmcBomQuota",
        payload.project_id,
        detail=f"lines={len(rows)}",
    )
    db.commit()
    return rows


def list_quotas(db: Session, tenant_id: int, project_id: Optional[int] = None):
    q = db.query(WmcBomQuota).filter_by(tenant_id=tenant_id, is_active=True)
    if project_id:
        q = q.filter_by(project_id=project_id)
    return q.order_by(WmcBomQuota.id).all()


def net_qty_map(
    db: Session,
    tenant_id: int,
    project_id: int,
    work_order_id: Optional[int] = None,
) -> Dict[int, Decimal]:
    """按物料汇总净领用量 = 已发领料 − 已退库。"""
    issue_q = (
        db.query(WmcIssueLine.material_id, WmcIssueLine.qty)
        .join(WmcIssue, WmcIssue.id == WmcIssueLine.issue_id)
        .filter(
            WmcIssue.tenant_id == tenant_id,
            WmcIssue.project_id == project_id,
            WmcIssue.status == ISSUE_ISSUED,
        )
    )
    if work_order_id is not None:
        issue_q = issue_q.filter(WmcIssue.work_order_id == work_order_id)

    totals: Dict[int, Decimal] = {}
    for mid, qv in issue_q.all():
        totals[mid] = totals.get(mid, Decimal("0")) + qty(qv)

    return_q = (
        db.query(WmcReturnLine.material_id, WmcReturnLine.qty)
        .join(WmcReturn, WmcReturn.id == WmcReturnLine.return_id)
        .filter(
            WmcReturn.tenant_id == tenant_id,
            WmcReturn.project_id == project_id,
            WmcReturn.status == RETURN_RETURNED,
        )
    )
    if work_order_id is not None:
        return_q = return_q.filter(WmcReturn.work_order_id == work_order_id)

    for mid, qv in return_q.all():
        totals[mid] = totals.get(mid, Decimal("0")) - qty(qv)
    return totals


def _period_filter(column, period: Optional[str]):
    if not period:
        return True
    return cast(column, String).like(f"{period}%")


def net_cost(
    db: Session,
    tenant_id: int,
    project_id: int,
    work_order_id: Optional[int] = None,
    period: Optional[str] = None,
) -> Decimal:
    issue_q = (
        db.query(WmcIssueLine.amount)
        .join(WmcIssue, WmcIssue.id == WmcIssueLine.issue_id)
        .filter(
            WmcIssue.tenant_id == tenant_id,
            WmcIssue.project_id == project_id,
            WmcIssue.status == ISSUE_ISSUED,
        )
    )
    return_q = (
        db.query(WmcReturnLine.amount)
        .join(WmcReturn, WmcReturn.id == WmcReturnLine.return_id)
        .filter(
            WmcReturn.tenant_id == tenant_id,
            WmcReturn.project_id == project_id,
            WmcReturn.status == RETURN_RETURNED,
        )
    )
    if work_order_id is not None:
        issue_q = issue_q.filter(WmcIssue.work_order_id == work_order_id)
        return_q = return_q.filter(WmcReturn.work_order_id == work_order_id)
    if period:
        issue_q = issue_q.filter(_period_filter(WmcIssue.issue_date, period))
        return_q = return_q.filter(_period_filter(WmcReturn.return_date, period))

    issued = sum((money(a) for (a,) in issue_q.all()), Decimal("0.00"))
    returned = sum((money(a) for (a,) in return_q.all()), Decimal("0.00"))
    return money(issued - returned)


def check_over_issue(
    db: Session,
    tenant_id: int,
    project_id: int,
    work_order_id: Optional[int],
    material_id: int,
    request_qty: Decimal,
) -> Tuple[bool, Decimal, Decimal, Optional[WmcBomQuota]]:
    """返回 (是否超领, 计划量, 当前净领, quota)。无限额时不拦截。"""
    quota = (
        db.query(WmcBomQuota)
        .filter_by(
            tenant_id=tenant_id,
            project_id=project_id,
            work_order_id=work_order_id,
            material_id=material_id,
            is_active=True,
        )
        .first()
    )
    if quota is None and work_order_id is not None:
        quota = (
            db.query(WmcBomQuota)
            .filter(
                WmcBomQuota.tenant_id == tenant_id,
                WmcBomQuota.project_id == project_id,
                WmcBomQuota.work_order_id.is_(None),
                WmcBomQuota.material_id == material_id,
                WmcBomQuota.is_active.is_(True),
            )
            .first()
        )
    if quota is None:
        return False, Decimal("0"), Decimal("0"), None

    nets = net_qty_map(db, tenant_id, project_id, work_order_id)
    current = nets.get(material_id, Decimal("0"))
    planned = qty(quota.planned_qty)
    if current + qty(request_qty) > planned:
        return True, planned, current, quota
    return False, planned, current, quota
