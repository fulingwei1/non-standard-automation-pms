# -*- coding: utf-8 -*-
"""采购/领料引用已作废 BOM 的硬拦截门禁。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.material import BomHeader, BomItem
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.services.bom_version_control.constants import BOM_STATUS_OBSOLETE
from app.services.bom_version_control.service import find_active_bom_version


def is_bom_version_control_active(db: Session, tenant_id: Optional[int] = None) -> bool:
    """租户是否已出现作废版本（启用过版本管控）。

    未启用时兼容放行老数据（多 RELEASED 并存），不破坏旧测试。
    一旦存在 OBSOLETE 或 superseded 链路，则对作废版硬拦截。
    """
    q = db.query(BomHeader.id).filter(
        (BomHeader.status == BOM_STATUS_OBSOLETE)
        | (BomHeader.superseded_by_id.isnot(None))
    )
    if tenant_id is not None:
        q = q.filter(
            (BomHeader.tenant_id == tenant_id) | (BomHeader.tenant_id.is_(None))
        )
    return q.limit(1).first() is not None


def _latest_active_hint(db: Session, bom: BomHeader) -> Dict[str, Any]:
    active = find_active_bom_version(db, bom_no=bom.bom_no)
    if not active:
        active = find_active_bom_version(
            db, project_id=bom.project_id, machine_id=bom.machine_id
        )
    if not active:
        return {"latest_version": None, "latest_bom_id": None}
    return {
        "latest_version": active.version,
        "latest_bom_id": active.id,
        "latest_bom_no": active.bom_no,
        "latest_status": active.status,
    }


def assert_bom_active_for_procurement(
    db: Session,
    *,
    bom: Optional[BomHeader] = None,
    bom_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
    skip_if_inactive: bool = True,
) -> Dict[str, Any]:
    """采购由 BOM 下单 / 提交 / 审批时拦截已作废版本。"""
    if bom is None and bom_id is not None:
        bom = db.query(BomHeader).filter(BomHeader.id == bom_id).first()
    if bom is None:
        return {"allowed": True, "message": "未关联 BOM，跳过版本校验"}

    if skip_if_inactive and not is_bom_version_control_active(db, tenant_id):
        return {"allowed": True, "message": "租户未启用 BOM 版本管控，兼容放行"}

    if bom.status == BOM_STATUS_OBSOLETE:
        hint = _latest_active_hint(db, bom)
        latest = hint.get("latest_version") or "（无）"
        raise HTTPException(
            status_code=400,
            detail={
                "message": (
                    f"禁止引用已作废 BOM 版本 {bom.bom_no} v{bom.version}；"
                    f"当前唯一有效版本为 v{latest}"
                ),
                "error_code": "BOM_VERSION_OBSOLETE",
                "bom_id": bom.id,
                "bom_no": bom.bom_no,
                "bom_version": bom.version,
                "bom_status": bom.status,
                **hint,
            },
        )

    return {
        "allowed": True,
        "bom_id": bom.id,
        "bom_version": bom.version,
        "bom_status": bom.status,
        "is_latest": bool(bom.is_latest),
    }


def resolve_bom_from_purchase_order(
    db: Session, order: PurchaseOrder
) -> Optional[BomHeader]:
    """从采购单明细的 bom_item_id 追溯所属 BOM。"""
    items = (
        db.query(PurchaseOrderItem)
        .filter(
            PurchaseOrderItem.order_id == order.id,
            PurchaseOrderItem.bom_item_id.isnot(None),
        )
        .all()
    )
    for item in items:
        bom_item = db.query(BomItem).filter(BomItem.id == item.bom_item_id).first()
        if bom_item:
            bom = db.query(BomHeader).filter(BomHeader.id == bom_item.bom_id).first()
            if bom:
                return bom
    return None


def assert_purchase_order_bom_active(
    db: Session,
    order: PurchaseOrder,
    *,
    tenant_id: Optional[int] = None,
    skip_if_inactive: bool = True,
) -> Dict[str, Any]:
    """采购单提交/审批时，若追溯到作废 BOM 则拦截。"""
    bom = resolve_bom_from_purchase_order(db, order)
    if bom is None:
        return {"allowed": True, "message": "采购单未关联 BOM 明细"}
    return assert_bom_active_for_procurement(
        db, bom=bom, tenant_id=tenant_id, skip_if_inactive=skip_if_inactive
    )


def assert_bom_active_for_requisition(
    db: Session,
    *,
    bom_id: Optional[int] = None,
    work_order: Any = None,
    tenant_id: Optional[int] = None,
    skip_if_inactive: bool = True,
) -> Dict[str, Any]:
    """领料出库主入口：工单/请求引用作废 BOM 时硬拦截。"""
    resolved_id = bom_id
    if resolved_id is None and work_order is not None:
        resolved_id = getattr(work_order, "bom_id", None)
    if resolved_id is None:
        return {"allowed": True, "message": "领料未关联 BOM，跳过版本校验"}
    return assert_bom_active_for_procurement(
        db,
        bom_id=int(resolved_id),
        tenant_id=tenant_id,
        skip_if_inactive=skip_if_inactive,
    )
