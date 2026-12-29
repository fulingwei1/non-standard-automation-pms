# -*- coding: utf-8 -*-
"""BOM 唯一生效版本：发布时作废旧版并记录替换链路。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.material import BomHeader, BomItem
from app.services.bom_version_control.constants import (
    ACTIVE_BOM_STATUSES,
    BOM_STATUS_OBSOLETE,
    BOM_STATUS_RELEASED,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_bom_item_key(item: BomItem) -> str:
    """物料比对键：优先 material_id，否则 material_code。"""
    if getattr(item, "material_id", None):
        return f"id:{item.material_id}"
    return f"code:{(item.material_code or '').strip().upper()}"


def find_active_bom_version(
    db: Session,
    *,
    bom_no: Optional[str] = None,
    project_id: Optional[int] = None,
    machine_id: Optional[int] = None,
    exclude_id: Optional[int] = None,
) -> Optional[BomHeader]:
    """查找同编码/同项目机台下当前唯一生效 BOM。"""
    q = db.query(BomHeader).filter(BomHeader.status.in_(ACTIVE_BOM_STATUSES))
    if bom_no:
        q = q.filter(BomHeader.bom_no == bom_no)
    if project_id is not None:
        q = q.filter(BomHeader.project_id == project_id)
    if machine_id is not None:
        q = q.filter(BomHeader.machine_id == machine_id)
    elif machine_id is None and bom_no is None and project_id is not None:
        q = q.filter(BomHeader.machine_id.is_(None))
    if exclude_id is not None:
        q = q.filter(BomHeader.id != exclude_id)
    # 优先 is_latest，其次最新 id
    return q.order_by(BomHeader.is_latest.desc(), BomHeader.id.desc()).first()


def diff_bom_items(
    old_items: List[BomItem],
    new_items: List[BomItem],
) -> Dict[str, List[Dict[str, Any]]]:
    """比对新旧 BOM 明细：新增 / 删减 / 规格数量变更。"""
    old_map = {get_bom_item_key(i): i for i in old_items}
    new_map = {get_bom_item_key(i): i for i in new_items}

    added: List[Dict[str, Any]] = []
    removed: List[Dict[str, Any]] = []
    changed: List[Dict[str, Any]] = []

    for key, new_item in new_map.items():
        if key not in old_map:
            added.append(_item_snapshot(new_item, change_type="ADDED"))
            continue
        old_item = old_map[key]
        qty_changed = float(old_item.quantity or 0) != float(new_item.quantity or 0)
        spec_changed = (old_item.specification or "") != (new_item.specification or "")
        drawing_changed = (old_item.drawing_no or "") != (new_item.drawing_no or "")
        if qty_changed or spec_changed or drawing_changed:
            changed.append(
                {
                    **_item_snapshot(new_item, change_type="CHANGED"),
                    "old_quantity": float(old_item.quantity or 0),
                    "new_quantity": float(new_item.quantity or 0),
                    "old_specification": old_item.specification,
                    "new_specification": new_item.specification,
                    "old_drawing_no": old_item.drawing_no,
                    "new_drawing_no": new_item.drawing_no,
                    "qty_changed": qty_changed,
                    "spec_changed": spec_changed or drawing_changed,
                }
            )

    for key, old_item in old_map.items():
        if key not in new_map:
            removed.append(_item_snapshot(old_item, change_type="REMOVED"))

    return {"added": added, "removed": removed, "changed": changed}


def _item_snapshot(item: BomItem, *, change_type: str) -> Dict[str, Any]:
    return {
        "change_type": change_type,
        "bom_item_id": item.id,
        "material_id": item.material_id,
        "material_code": item.material_code,
        "material_name": item.material_name,
        "specification": item.specification,
        "drawing_no": item.drawing_no,
        "quantity": float(item.quantity or 0),
        "unit": item.unit,
    }


def release_and_supersede_previous(
    db: Session,
    bom: BomHeader,
    *,
    approved_by: Optional[int] = None,
    change_note: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Tuple[BomHeader, List[BomHeader]]:
    """将当前 BOM 发布为唯一生效版本，并作废同编号其他生效版本。

    Returns:
        (released_bom, list_of_obsoleted_boms)
    """
    ts = now or _utc_now()

    previous = (
        db.query(BomHeader)
        .filter(
            BomHeader.bom_no == bom.bom_no,
            BomHeader.id != bom.id,
            BomHeader.status.in_(ACTIVE_BOM_STATUSES),
        )
        .all()
    )

    # 同编号全部标记非最新
    db.query(BomHeader).filter(
        BomHeader.bom_no == bom.bom_no,
        BomHeader.id != bom.id,
    ).update({"is_latest": False}, synchronize_session=False)

    obsoleted: List[BomHeader] = []
    for old in previous:
        old.status = BOM_STATUS_OBSOLETE
        old.is_latest = False
        old.superseded_by_id = bom.id
        old.superseded_at = ts
        obsoleted.append(old)
        db.add(old)

    # 记录替换来源：优先上一生效版
    if previous:
        # 取原 is_latest 或最大 id
        source = max(previous, key=lambda b: (bool(b.is_latest), b.id or 0))
        bom.replaced_from_id = source.id

    bom.status = BOM_STATUS_RELEASED
    bom.is_latest = True
    bom.effective_at = ts
    bom.approved_by = approved_by
    bom.approved_at = ts
    if change_note:
        bom.remark = change_note
    db.add(bom)
    db.flush()
    return bom, obsoleted
