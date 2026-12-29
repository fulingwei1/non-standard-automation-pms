# -*- coding: utf-8 -*-
"""存货/在产品盘点与差异审批服务。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.shipped_goods_audit import (
    SgaStockCountApprovalLog,
    SgaStockCountLine,
    SgaStockCountTask,
    SgaStockCountVariance,
)
from app.schemas.shipped_goods_audit import (
    StockCountLineCreate,
    StockCountTaskCreate,
    VarianceActionRequest,
)
from app.services.shipped_goods_audit.numbers import build_no

VALID_COUNT_TYPES = {"FULL", "SAMPLE", "WIP", "CUSTOMER_SITE"}


def _money(value: Decimal | float | int | None) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _qty(value: Decimal | float | int | None) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.0001"))


def _diff(book_qty, counted_qty, unit_cost) -> tuple[Decimal, Decimal]:
    diff_qty = _qty(counted_qty) - _qty(book_qty)
    diff_amount = _money(diff_qty * _money(unit_cost))
    return diff_qty, diff_amount


def _next_task_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(SgaStockCountTask).filter(SgaStockCountTask.tenant_id == tenant_id).count()
    )
    return build_no("SCT", count + 1)


def _next_variance_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(SgaStockCountVariance)
        .filter(SgaStockCountVariance.tenant_id == tenant_id)
        .count()
    )
    return build_no("SCV", count + 1)


def _add_line(
    db: Session,
    tenant_id: int,
    task_id: int,
    payload: StockCountLineCreate,
) -> SgaStockCountLine:
    diff_qty, diff_amount = _diff(
        payload.book_qty, payload.counted_qty, payload.unit_cost
    )
    line = SgaStockCountLine(
        tenant_id=tenant_id,
        task_id=task_id,
        material_code=payload.material_code,
        material_name=payload.material_name,
        location=payload.location,
        book_qty=_qty(payload.book_qty),
        counted_qty=_qty(payload.counted_qty),
        unit_cost=_money(payload.unit_cost),
        diff_qty=diff_qty,
        diff_amount=diff_amount,
        remark=payload.remark,
    )
    db.add(line)
    return line


def create_task(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: StockCountTaskCreate,
) -> SgaStockCountTask:
    count_type = (payload.count_type or "FULL").upper()
    if count_type not in VALID_COUNT_TYPES:
        raise ValueError("无效的盘点类型")

    task = SgaStockCountTask(
        tenant_id=tenant_id,
        task_no=_next_task_no(db, tenant_id),
        title=payload.title,
        count_type=count_type,
        count_date=payload.count_date,
        warehouse_name=payload.warehouse_name,
        status="DRAFT",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(task)
    db.flush()
    for line_payload in payload.lines or []:
        _add_line(db, tenant_id, task.id, line_payload)
    if payload.lines:
        task.status = "COUNTING"
    db.commit()
    db.refresh(task)
    return task


def add_lines(
    db: Session,
    task: SgaStockCountTask,
    lines: list[StockCountLineCreate],
) -> list[SgaStockCountLine]:
    if task.status in ("SUBMITTED", "CLOSED"):
        raise ValueError("已提交/关闭的盘点任务不可再录入")
    created = []
    for payload in lines:
        created.append(_add_line(db, task.tenant_id, task.id, payload))
    task.status = "COUNTING"
    db.commit()
    for line in created:
        db.refresh(line)
    return created


def task_diff_total(db: Session, task_id: int) -> Decimal:
    lines = (
        db.query(SgaStockCountLine).filter(SgaStockCountLine.task_id == task_id).all()
    )
    return sum((_money(line.diff_amount) for line in lines), Decimal("0.00"))


def submit_variance(
    db: Session,
    task: SgaStockCountTask,
    user_id: int,
) -> SgaStockCountVariance:
    if task.status == "CLOSED":
        raise ValueError("已关闭任务不可提交差异")
    existing = (
        db.query(SgaStockCountVariance)
        .filter(
            SgaStockCountVariance.task_id == task.id,
            SgaStockCountVariance.status.notin_(["REJECTED"]),
        )
        .first()
    )
    if existing:
        raise ValueError("该盘点任务已有进行中的差异单")

    total = task_diff_total(db, task.id)
    variance = SgaStockCountVariance(
        tenant_id=task.tenant_id,
        task_id=task.id,
        variance_no=_next_variance_no(db, task.tenant_id),
        total_diff_amount=total,
        status="PENDING_WAREHOUSE",
        created_by=user_id,
    )
    db.add(variance)
    db.flush()
    _log(
        db,
        variance,
        user_id,
        "SUBMIT",
        None,
        "PENDING_WAREHOUSE",
        "提交仓库/生产复核",
    )
    task.status = "SUBMITTED"
    db.commit()
    db.refresh(variance)
    return variance


def _log(
    db: Session,
    variance: SgaStockCountVariance,
    actor_id: int,
    action: str,
    from_status: str | None,
    to_status: str,
    note: str = "",
) -> None:
    db.add(
        SgaStockCountApprovalLog(
            tenant_id=variance.tenant_id,
            variance_id=variance.id,
            actor_id=actor_id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            note=note or "",
        )
    )


def warehouse_approve(
    db: Session,
    variance: SgaStockCountVariance,
    user_id: int,
    payload: VarianceActionRequest | None = None,
) -> SgaStockCountVariance:
    if variance.status != "PENDING_WAREHOUSE":
        raise ValueError("当前不在仓库复核节点")
    from_status = variance.status
    variance.status = "PENDING_FINANCE"
    variance.warehouse_reviewer_id = user_id
    variance.warehouse_reviewed_at = datetime.now()
    _log(
        db,
        variance,
        user_id,
        "WAREHOUSE_APPROVE",
        from_status,
        "PENDING_FINANCE",
        (payload.note if payload else "") or "仓库/生产复核通过",
    )
    db.commit()
    db.refresh(variance)
    return variance


def finance_approve(
    db: Session,
    variance: SgaStockCountVariance,
    user_id: int,
    payload: VarianceActionRequest | None = None,
) -> SgaStockCountVariance:
    if variance.status != "PENDING_FINANCE":
        raise ValueError("当前不在财务审批节点")
    from_status = variance.status
    variance.status = "APPROVED"
    variance.finance_approver_id = user_id
    variance.finance_approved_at = datetime.now()
    task = db.query(SgaStockCountTask).filter(SgaStockCountTask.id == variance.task_id).first()
    if task:
        task.status = "CLOSED"
    _log(
        db,
        variance,
        user_id,
        "FINANCE_APPROVE",
        from_status,
        "APPROVED",
        (payload.note if payload else "") or "财务审批通过",
    )
    db.commit()
    db.refresh(variance)
    return variance


def reject_variance(
    db: Session,
    variance: SgaStockCountVariance,
    user_id: int,
    payload: VarianceActionRequest,
) -> SgaStockCountVariance:
    if variance.status not in ("PENDING_WAREHOUSE", "PENDING_FINANCE"):
        raise ValueError("当前状态不可驳回")
    reason = payload.reject_reason or payload.note
    if not reason:
        raise ValueError("驳回必须填写原因")
    from_status = variance.status
    variance.status = "REJECTED"
    variance.reject_reason = reason
    task = db.query(SgaStockCountTask).filter(SgaStockCountTask.id == variance.task_id).first()
    if task:
        task.status = "COUNTING"
    _log(db, variance, user_id, "REJECT", from_status, "REJECTED", reason)
    db.commit()
    db.refresh(variance)
    return variance


def get_task(db: Session, task_id: int) -> SgaStockCountTask | None:
    return db.query(SgaStockCountTask).filter(SgaStockCountTask.id == task_id).first()


def get_variance(db: Session, variance_id: int) -> SgaStockCountVariance | None:
    return (
        db.query(SgaStockCountVariance)
        .filter(SgaStockCountVariance.id == variance_id)
        .first()
    )


def list_approval_logs(
    db: Session, variance_id: int
) -> list[SgaStockCountApprovalLog]:
    return (
        db.query(SgaStockCountApprovalLog)
        .filter(SgaStockCountApprovalLog.variance_id == variance_id)
        .order_by(SgaStockCountApprovalLog.id.asc())
        .all()
    )
