# -*- coding: utf-8 -*-
"""长交期关键件提前请购/锁货。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.long_lead_kit import LongLeadEarlyLock
from app.models.material import Material
from app.models.purchase import PurchaseOrder
from app.services.long_lead_kit.engine import early_lock_status_from_context
from app.services.long_lead_kit.helpers import (
    get_open_po_context,
    get_project,
    tenant_filter,
    to_decimal,
)

VALID_LOCK_STATUSES = ("PENDING", "LOCKED", "ORDERED", "ARRIVED", "DELAYED")


def _gen_lock_no(db: Session, tenant_id: Optional[int]) -> str:
    today = date.today().strftime("%Y%m%d")
    prefix = f"EL{today}"
    query = db.query(LongLeadEarlyLock).filter(LongLeadEarlyLock.lock_no.like(f"{prefix}%"))
    query = tenant_filter(query, LongLeadEarlyLock, tenant_id)
    count = query.count()
    return f"{prefix}{count + 1:04d}"


def create_early_lock(
    db: Session,
    *,
    project_id: int,
    material_id: int,
    quantity: float = 1,
    workstation_code: Optional[str] = None,
    target_date: Optional[date] = None,
    eta: Optional[date] = None,
    bom_item_id: Optional[int] = None,
    purchase_request_id: Optional[int] = None,
    purchase_order_id: Optional[int] = None,
    lock_status: str = "PENDING",
    remark: Optional[str] = None,
    is_manual: bool = True,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadEarlyLock:
    get_project(db, project_id, tenant_id)
    material = db.query(Material).filter(Material.id == material_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="物料不存在")

    status_val = (lock_status or "PENDING").upper()
    if status_val not in VALID_LOCK_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效锁货状态: {lock_status}",
        )

    po_no = None
    if purchase_order_id:
        po = db.query(PurchaseOrder).filter(PurchaseOrder.id == purchase_order_id).first()
        if po:
            po_no = po.order_no
            if not eta:
                eta = po.promised_date

    # 若已有采购单上下文，自动推进状态
    po_ctx = get_open_po_context(db, material_id, project_id)
    if po_ctx["has_purchase_order"] and not purchase_order_id:
        purchase_order_id = po_ctx["purchase_order_id"]
        po_no = po_ctx["purchase_order_no"]
        eta = eta or po_ctx["eta"]
    status_val = early_lock_status_from_context(
        current=status_val,
        has_purchase_order=bool(purchase_order_id or po_ctx["has_purchase_order"]),
        is_arrived=False,
        eta=eta,
        target_date=target_date,
    )

    lock = LongLeadEarlyLock(
        tenant_id=tenant_id,
        lock_no=_gen_lock_no(db, tenant_id),
        project_id=project_id,
        workstation_code=workstation_code,
        material_id=material_id,
        material_code=material.material_code,
        material_name=material.material_name,
        quantity=to_decimal(quantity),
        target_date=target_date,
        eta=eta,
        lock_status=status_val,
        purchase_request_id=purchase_request_id,
        purchase_order_id=purchase_order_id,
        purchase_order_no=po_no,
        bom_item_id=bom_item_id,
        is_manual=is_manual,
        remark=remark,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(lock)
    db.commit()
    db.refresh(lock)
    return lock


def get_early_lock(
    db: Session, lock_id: int, tenant_id: Optional[int] = None
) -> LongLeadEarlyLock:
    query = db.query(LongLeadEarlyLock).filter(LongLeadEarlyLock.id == lock_id)
    query = tenant_filter(query, LongLeadEarlyLock, tenant_id)
    lock = query.first()
    if not lock:
        raise HTTPException(status_code=404, detail="锁货记录不存在")
    return lock


def list_early_locks(
    db: Session,
    *,
    tenant_id: Optional[int] = None,
    project_id: Optional[int] = None,
    material_id: Optional[int] = None,
    lock_status: Optional[str] = None,
    workstation_code: Optional[str] = None,
) -> List[LongLeadEarlyLock]:
    query = db.query(LongLeadEarlyLock)
    query = tenant_filter(query, LongLeadEarlyLock, tenant_id)
    if project_id:
        query = query.filter(LongLeadEarlyLock.project_id == project_id)
    if material_id:
        query = query.filter(LongLeadEarlyLock.material_id == material_id)
    if lock_status:
        query = query.filter(LongLeadEarlyLock.lock_status == lock_status.upper())
    if workstation_code:
        query = query.filter(LongLeadEarlyLock.workstation_code == workstation_code)
    return query.order_by(LongLeadEarlyLock.id.desc()).all()


def update_early_lock_status(
    db: Session,
    lock_id: int,
    *,
    lock_status: str,
    eta: Optional[date] = None,
    purchase_order_id: Optional[int] = None,
    purchase_request_id: Optional[int] = None,
    remark: Optional[str] = None,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadEarlyLock:
    lock = get_early_lock(db, lock_id, tenant_id)
    status_val = lock_status.upper()
    if status_val not in VALID_LOCK_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效锁货状态: {lock_status}",
        )
    lock.lock_status = status_val
    if eta is not None:
        lock.eta = eta
    if purchase_order_id is not None:
        lock.purchase_order_id = purchase_order_id
        po = db.query(PurchaseOrder).filter(PurchaseOrder.id == purchase_order_id).first()
        if po:
            lock.purchase_order_no = po.order_no
    if purchase_request_id is not None:
        lock.purchase_request_id = purchase_request_id
    if remark is not None:
        lock.remark = remark
    lock.updated_by = user_id
    db.commit()
    db.refresh(lock)
    return lock


def sync_early_lock_from_purchase(
    db: Session,
    lock_id: int,
    *,
    tenant_id: Optional[int] = None,
    today: Optional[date] = None,
) -> LongLeadEarlyLock:
    """联动采购订单 ETA 变更，刷新锁货状态。"""
    lock = get_early_lock(db, lock_id, tenant_id)
    po_ctx = get_open_po_context(db, lock.material_id, lock.project_id)
    if po_ctx["has_purchase_order"]:
        lock.purchase_order_id = po_ctx["purchase_order_id"]
        lock.purchase_order_no = po_ctx["purchase_order_no"]
        if po_ctx["eta"]:
            lock.eta = po_ctx["eta"]

    is_arrived = lock.lock_status == "ARRIVED"
    if lock.purchase_order_id:
        # 简单到货判定：ETA 已过且状态曾为 ORDERED 时不自动 ARRIVED，需人工确认
        pass

    lock.lock_status = early_lock_status_from_context(
        current=lock.lock_status,
        has_purchase_order=bool(lock.purchase_order_id or po_ctx["has_purchase_order"]),
        is_arrived=is_arrived,
        eta=lock.eta,
        target_date=lock.target_date,
        today=today or date.today(),
    )
    lock.updated_by = lock.updated_by
    db.commit()
    db.refresh(lock)
    return lock


def auto_identify_and_draft_locks(
    db: Session,
    *,
    project_id: int,
    long_lead_rows: List[Dict[str, Any]],
    tenant_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> List[LongLeadEarlyLock]:
    """
    对识别出的长交期关键件，若尚无锁货记录则自动起草 PENDING 锁货。
    不覆盖人工已有记录。
    """
    created: List[LongLeadEarlyLock] = []
    existing = list_early_locks(db, tenant_id=tenant_id, project_id=project_id)
    existing_keys = {(e.material_id, e.workstation_code or "") for e in existing}

    for row in long_lead_rows:
        mid = row.get("material_id")
        if not mid:
            continue
        ws = row.get("workstation_code") or row.get("assembly_stage_code") or ""
        if (mid, ws) in existing_keys:
            continue
        if row.get("is_kitted"):
            continue
        lock = create_early_lock(
            db,
            project_id=project_id,
            material_id=mid,
            quantity=row.get("required_qty") or 1,
            workstation_code=ws or None,
            target_date=(
                date.fromisoformat(row["required_date"])
                if row.get("required_date")
                else None
            ),
            eta=date.fromisoformat(row["eta"]) if row.get("eta") else None,
            bom_item_id=row.get("bom_item_id"),
            purchase_order_id=row.get("purchase_order_id"),
            lock_status="PENDING",
            is_manual=False,
            remark="系统按长交期阈值自动起草",
            user_id=user_id,
            tenant_id=tenant_id,
        )
        created.append(lock)
        existing_keys.add((mid, ws))
    return created
