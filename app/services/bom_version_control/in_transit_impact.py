# -*- coding: utf-8 -*-
"""BOM 换版后扫描在途采购并生成影响处理清单。"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.bom_version_control import BomChangePurchaseImpact
from app.models.material import BomHeader, BomItem
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.services.bom_version_control.constants import (
    IMPACT_CANCEL,
    IMPACT_NOTIFY_DRAWING,
    IMPACT_OBSOLETE_RISK,
    IMPACT_QTY_CHANGE,
    IN_TRANSIT_PO_STATUSES,
)
from app.services.bom_version_control.service import diff_bom_items, get_bom_item_key

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ensure_table(db: Session) -> None:
    bind = db.get_bind()
    BomChangePurchaseImpact.__table__.create(bind=bind, checkfirst=True)


def _to_decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def scan_and_record_in_transit_impacts(
    db: Session,
    *,
    old_bom: BomHeader,
    new_bom: BomHeader,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
    notify: bool = True,
) -> List[Dict[str, Any]]:
    """比对新旧 BOM，扫描项目中已下单未完全入库的采购单，生成影响清单。"""
    _ensure_table(db)

    old_items = list(old_bom.items.all()) if hasattr(old_bom.items, "all") else list(old_bom.items)
    new_items = list(new_bom.items.all()) if hasattr(new_bom.items, "all") else list(new_bom.items)
    diff = diff_bom_items(old_items, new_items)

    old_item_ids = [i.id for i in old_items if i.id]
    if not old_item_ids and not diff["added"]:
        return []

    # 在途采购：明细挂在旧 BOM 行上，且未完全入库
    po_items: List[PurchaseOrderItem] = []
    if old_item_ids:
        po_items = (
            db.query(PurchaseOrderItem)
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
            .filter(
                PurchaseOrderItem.bom_item_id.in_(old_item_ids),
                PurchaseOrder.status.in_(IN_TRANSIT_PO_STATUSES),
            )
            .all()
        )

    # 同项目下也可按物料编码匹配（无 bom_item_id 的兼容路径）
    project_id = new_bom.project_id or old_bom.project_id
    material_codes = {
        (i.get("material_code") or "").strip().upper()
        for group in (diff["removed"], diff["changed"])
        for i in group
        if i.get("material_code")
    }
    if project_id and material_codes:
        extra = (
            db.query(PurchaseOrderItem)
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.order_id)
            .filter(
                PurchaseOrder.project_id == project_id,
                PurchaseOrder.status.in_(IN_TRANSIT_PO_STATUSES),
            )
            .all()
        )
        existing_ids = {p.id for p in po_items}
        for row in extra:
            code = (row.material_code or "").strip().upper()
            if code in material_codes and row.id not in existing_ids:
                po_items.append(row)

    old_by_key = {get_bom_item_key(i): i for i in old_items}

    def _diff_key(entry: Dict[str, Any]) -> str:
        if entry.get("material_id"):
            return f"id:{entry['material_id']}"
        return f"code:{(entry.get('material_code') or '').strip().upper()}"

    removed_keys = {_diff_key(r) for r in diff["removed"]}
    changed_by_key = {_diff_key(c): c for c in diff["changed"]}

    created_rows: List[BomChangePurchaseImpact] = []
    for poi in po_items:
        ordered = _to_decimal(poi.quantity)
        received = _to_decimal(poi.received_qty)
        open_qty = ordered - received
        if open_qty <= 0:
            continue

        bom_item = None
        if poi.bom_item_id:
            bom_item = db.query(BomItem).filter(BomItem.id == poi.bom_item_id).first()
        key = get_bom_item_key(bom_item) if bom_item else (
            f"code:{(poi.material_code or '').strip().upper()}"
        )

        impact_action = None
        change_type = None
        old_qty = None
        new_qty = None
        obsolete_qty = Decimal("0")
        detail_parts: List[str] = []

        if key in removed_keys:
            impact_action = IMPACT_CANCEL
            change_type = "REMOVED"
            obsolete_qty = open_qty
            detail_parts.append("新版 BOM 已删除该物料，建议取消在途采购")
        elif key in changed_by_key:
            ch = changed_by_key[key]
            change_type = "CHANGED"
            old_qty = _to_decimal(ch.get("old_quantity"))
            new_qty = _to_decimal(ch.get("new_quantity"))
            if ch.get("qty_changed") and new_qty < ordered:
                impact_action = IMPACT_QTY_CHANGE
                obsolete_qty = max(ordered - new_qty, Decimal("0"))
                detail_parts.append(
                    f"需求数量 {float(old_qty)} → {float(new_qty)}，建议改量"
                )
            if ch.get("spec_changed"):
                impact_action = impact_action or IMPACT_NOTIFY_DRAWING
                detail_parts.append("规格/图号变更，需通知供应商换图")
            if obsolete_qty > 0 and impact_action != IMPACT_CANCEL:
                # 叠加呆滞风险标注
                if impact_action == IMPACT_QTY_CHANGE:
                    detail_parts.append("改量后存在潜在呆滞风险")
                else:
                    impact_action = IMPACT_OBSOLETE_RISK
                    detail_parts.append("规格变更可能导致已订物料呆滞")
        else:
            continue

        if not impact_action:
            continue

        unit_price = _to_decimal(poi.unit_price)
        row = BomChangePurchaseImpact(
            tenant_id=tenant_id or getattr(new_bom, "tenant_id", None),
            project_id=project_id,
            old_bom_id=old_bom.id,
            new_bom_id=new_bom.id,
            bom_no=new_bom.bom_no,
            old_version=old_bom.version,
            new_version=new_bom.version,
            purchase_order_id=poi.order_id,
            purchase_order_no=getattr(
                db.query(PurchaseOrder).filter(PurchaseOrder.id == poi.order_id).first(),
                "order_no",
                None,
            ),
            purchase_order_item_id=poi.id,
            supplier_id=getattr(
                db.query(PurchaseOrder).filter(PurchaseOrder.id == poi.order_id).first(),
                "supplier_id",
                None,
            ),
            material_id=poi.material_id,
            material_code=poi.material_code,
            material_name=poi.material_name,
            impact_action=impact_action,
            change_type=change_type,
            ordered_qty=ordered,
            received_qty=received,
            open_qty=open_qty,
            old_quantity=old_qty,
            new_quantity=new_qty,
            potential_obsolete_qty=obsolete_qty,
            potential_obsolete_amount=(obsolete_qty * unit_price).quantize(Decimal("0.01")),
            status="OPEN",
            detail="; ".join(detail_parts),
            created_by=user_id,
        )
        # 修正 purchase_order_no / supplier（避免重复查询）
        order = db.query(PurchaseOrder).filter(PurchaseOrder.id == poi.order_id).first()
        if order:
            row.purchase_order_no = order.order_no
            row.supplier_id = order.supplier_id

        db.add(row)
        created_rows.append(row)

    # 删减物料但无在途 PO 时，仍记录呆滞风险占位（便于前端展示）
    matched_keys = set()
    for row in created_rows:
        code = (row.material_code or "").strip().upper()
        matched_keys.add(f"code:{code}")

    for removed in diff["removed"]:
        key = (
            f"id:{removed['material_id']}"
            if removed.get("material_id")
            else f"code:{(removed.get('material_code') or '').strip().upper()}"
        )
        code_key = f"code:{(removed.get('material_code') or '').strip().upper()}"
        if code_key in matched_keys or key in matched_keys:
            continue
        # 检查旧行是否已有采购数量但无在途单（已入库呆滞）
        old_item = old_by_key.get(key)
        purchased = _to_decimal(getattr(old_item, "purchased_qty", 0) if old_item else 0)
        received = _to_decimal(getattr(old_item, "received_qty", 0) if old_item else 0)
        if purchased <= 0 and received <= 0:
            continue
        row = BomChangePurchaseImpact(
            tenant_id=tenant_id or getattr(new_bom, "tenant_id", None),
            project_id=project_id,
            old_bom_id=old_bom.id,
            new_bom_id=new_bom.id,
            bom_no=new_bom.bom_no,
            old_version=old_bom.version,
            new_version=new_bom.version,
            material_id=removed.get("material_id"),
            material_code=removed.get("material_code"),
            material_name=removed.get("material_name"),
            impact_action=IMPACT_OBSOLETE_RISK,
            change_type="REMOVED",
            ordered_qty=purchased,
            received_qty=received,
            open_qty=max(purchased - received, Decimal("0")),
            old_quantity=_to_decimal(removed.get("quantity")),
            new_quantity=Decimal("0"),
            potential_obsolete_qty=received if received > 0 else purchased,
            potential_obsolete_amount=Decimal("0"),
            status="OPEN",
            detail="物料已从新版 BOM 删除，已采购/入库部分存在呆滞风险",
            created_by=user_id,
        )
        db.add(row)
        created_rows.append(row)

    db.flush()

    results = [_serialize_impact(r) for r in created_rows]

    if notify and results:
        _notify_impacts(
            db,
            tenant_id=tenant_id or getattr(new_bom, "tenant_id", None),
            new_bom=new_bom,
            impacts=results,
            user_id=user_id,
        )

    return results


def list_purchase_impacts_for_bom(
    db: Session,
    bom_id: int,
    *,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """查询某 BOM（作为新版或旧版）相关的采购影响清单。"""
    _ensure_table(db)
    q = db.query(BomChangePurchaseImpact).filter(
        (BomChangePurchaseImpact.new_bom_id == bom_id)
        | (BomChangePurchaseImpact.old_bom_id == bom_id)
    )
    if status:
        q = q.filter(BomChangePurchaseImpact.status == status)
    rows = q.order_by(BomChangePurchaseImpact.id.desc()).all()
    return [_serialize_impact(r) for r in rows]


def _serialize_impact(row: BomChangePurchaseImpact) -> Dict[str, Any]:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "old_bom_id": row.old_bom_id,
        "new_bom_id": row.new_bom_id,
        "bom_no": row.bom_no,
        "old_version": row.old_version,
        "new_version": row.new_version,
        "purchase_order_id": row.purchase_order_id,
        "purchase_order_no": row.purchase_order_no,
        "purchase_order_item_id": row.purchase_order_item_id,
        "supplier_id": row.supplier_id,
        "material_id": row.material_id,
        "material_code": row.material_code,
        "material_name": row.material_name,
        "impact_action": row.impact_action,
        "change_type": row.change_type,
        "ordered_qty": float(row.ordered_qty or 0),
        "received_qty": float(row.received_qty or 0),
        "open_qty": float(row.open_qty or 0),
        "old_quantity": float(row.old_quantity) if row.old_quantity is not None else None,
        "new_quantity": float(row.new_quantity) if row.new_quantity is not None else None,
        "potential_obsolete_qty": float(row.potential_obsolete_qty or 0),
        "potential_obsolete_amount": float(row.potential_obsolete_amount or 0),
        "status": row.status,
        "detail": row.detail,
        "notified_at": row.notified_at.isoformat() + "Z" if row.notified_at else None,
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
    }


def _notify_impacts(
    db: Session,
    *,
    tenant_id: Optional[int],
    new_bom: BomHeader,
    impacts: List[Dict[str, Any]],
    user_id: Optional[int],
) -> None:
    """接入飞书/通知钩子；未启用时静默跳过。"""
    try:
        from app.services.feishu_integration.hooks import notify_ipo_control

        summary = (
            f"BOM {new_bom.bom_no} 换版至 v{new_bom.version}，"
            f"发现 {len(impacts)} 条在途采购影响需处理"
        )
        actions = {}
        for item in impacts:
            actions[item["impact_action"]] = actions.get(item["impact_action"], 0) + 1
        content = summary + "；" + "，".join(f"{k}:{v}" for k, v in actions.items())
        result = notify_ipo_control(
            db,
            tenant_id,
            control_code="BOM_VERSION_CHANGE",
            module="bom",
            message=content,
            triggered_by=user_id,
        )
        if result and not result.get("skipped"):
            now = _utc_now()
            db.query(BomChangePurchaseImpact).filter(
                BomChangePurchaseImpact.new_bom_id == new_bom.id,
                BomChangePurchaseImpact.notified_at.is_(None),
            ).update({"notified_at": now}, synchronize_session=False)
            db.flush()
    except Exception as exc:  # noqa: BLE001
        logger.warning("BOM换版采购影响通知静默跳过: %s", exc)
