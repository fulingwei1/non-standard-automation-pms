"""呆滞料匹配（精确同料号 + 规格替代）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.inventory_tracking import MaterialStock
from app.models.material import Material
from app.services.inventory_aging_impairment.aging import _inbound_date
from app.services.inventory_aging_impairment.rules import (
    BUCKET_LABELS,
    aging_bucket,
    aging_days,
    infer_stale_reason,
    money,
    to_date,
)

ACTIONS = {
    "PREFER_ISSUE": "优先领用",
    "ALT_REUSE": "替代复用",
}


def _qty(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _available(stock: MaterialStock) -> Decimal:
    if stock.available_quantity is not None:
        return _qty(stock.available_quantity)
    return max(_qty(stock.quantity) - _qty(stock.reserved_quantity), Decimal("0"))


def _is_stale_stock(stock: MaterialStock, as_of: date) -> Optional[Dict[str, Any]]:
    inbound = _inbound_date(stock)
    days = aging_days(inbound, as_of)
    bucket = aging_bucket(days)
    last_issue = to_date(stock.last_out_date)
    reason = infer_stale_reason(
        aging_bucket_code=bucket,
        last_issue=last_issue,
        as_of=as_of,
        status=stock.status,
    )
    if reason is None:
        return None
    return {
        "aging_days": days,
        "aging_bucket": bucket,
        "stale_reason": reason,
    }


def _candidate_payload(
    stock: MaterialStock,
    material: Optional[Material],
    stale_meta: Dict[str, Any],
    *,
    match_type: str,
    demand_qty: Decimal,
) -> Dict[str, Any]:
    avail = _available(stock)
    unit = _qty(stock.unit_price)
    reusable = min(avail, demand_qty) if demand_qty > 0 else avail
    saved = money(reusable * unit)
    action = "PREFER_ISSUE" if match_type == "EXACT" else "ALT_REUSE"
    return {
        "stock_id": stock.id,
        "material_id": stock.material_id,
        "material_code": stock.material_code,
        "material_name": stock.material_name,
        "specification": getattr(material, "specification", None) or "",
        "category_id": getattr(material, "category_id", None),
        "location": stock.location or "",
        "batch_number": stock.batch_number or "",
        "available_qty": str(avail),
        "unit_cost": str(money(unit)),
        "aging_days": stale_meta["aging_days"],
        "aging_bucket": stale_meta["aging_bucket"],
        "aging_bucket_label": BUCKET_LABELS.get(
            stale_meta["aging_bucket"], stale_meta["aging_bucket"]
        ),
        "match_type": match_type,
        "suggested_action": action,
        "suggested_action_label": ACTIONS[action],
        "estimated_savings": str(saved),
        "demand_qty": str(demand_qty) if demand_qty else None,
        "reusable_qty": str(reusable),
    }


def _load_materials(
    db: Session, tenant_id: int, stocks: List[MaterialStock]
) -> Dict[int, Material]:
    ids = {s.material_id for s in stocks if s.material_id}
    if not ids:
        return {}
    rows = (
        db.query(Material)
        .filter(Material.tenant_id == tenant_id, Material.id.in_(ids))
        .all()
    )
    return {m.id: m for m in rows}


def check_slow_moving_reuse_candidates(
    db: Session,
    tenant_id: int,
    items: Iterable[Dict[str, Any]],
    *,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    """轻量校验：按物料批量匹配可用呆滞料（精确 + 规格替代）。

    items 元素支持: material_id / material_code / keyword / category_id / quantity
    """
    as_of = as_of or date.today()
    item_list = list(items or [])
    hits: List[Dict[str, Any]] = []
    for idx, raw in enumerate(item_list):
        demand = _qty(raw.get("quantity") or raw.get("qty") or 0)
        exact, alts = _match_one(db, tenant_id, raw, demand, as_of)
        if exact or alts:
            hits.append(
                {
                    "index": idx,
                    "query": {
                        "material_id": raw.get("material_id"),
                        "material_code": raw.get("material_code"),
                        "keyword": raw.get("keyword"),
                        "category_id": raw.get("category_id"),
                        "quantity": str(demand) if demand else None,
                    },
                    "exact": exact,
                    "alternatives": alts,
                    "has_candidates": True,
                }
            )
        else:
            hits.append(
                {
                    "index": idx,
                    "query": {
                        "material_id": raw.get("material_id"),
                        "material_code": raw.get("material_code"),
                        "keyword": raw.get("keyword"),
                        "category_id": raw.get("category_id"),
                        "quantity": str(demand) if demand else None,
                    },
                    "exact": [],
                    "alternatives": [],
                    "has_candidates": False,
                }
            )
    return {
        "as_of_date": as_of.isoformat(),
        "hit_count": sum(1 for h in hits if h["has_candidates"]),
        "items": hits,
    }


def _match_one(
    db: Session,
    tenant_id: int,
    raw: Dict[str, Any],
    demand: Decimal,
    as_of: date,
) -> tuple:
    material_id = raw.get("material_id")
    material_code = (raw.get("material_code") or "").strip()
    keyword = (raw.get("keyword") or raw.get("name") or "").strip()
    category_id = raw.get("category_id")
    specification = (raw.get("specification") or "").strip()

    stocks = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tenant_id,
            MaterialStock.quantity > 0,
            or_(
                MaterialStock.available_quantity > 0,
                MaterialStock.available_quantity.is_(None),
            ),
        )
        .all()
    )
    materials = _load_materials(db, tenant_id, stocks)
    exact: List[Dict[str, Any]] = []
    alts: List[Dict[str, Any]] = []

    # 解析目标物料，便于同类规格匹配
    target = None
    if material_id:
        target = db.get(Material, material_id)
    elif material_code:
        target = (
            db.query(Material)
            .filter(
                Material.tenant_id == tenant_id,
                Material.material_code == material_code,
            )
            .first()
        )
    if target:
        category_id = category_id or target.category_id
        specification = specification or (target.specification or "")
        material_id = material_id or target.id
        material_code = material_code or target.material_code

    for stock in stocks:
        avail = _available(stock)
        if avail <= 0:
            continue
        stale_meta = _is_stale_stock(stock, as_of)
        if not stale_meta:
            continue
        mat = materials.get(stock.material_id)
        is_exact = False
        if material_id and stock.material_id == material_id:
            is_exact = True
        elif material_code and stock.material_code == material_code:
            is_exact = True
        if is_exact:
            exact.append(
                _candidate_payload(
                    stock, mat, stale_meta, match_type="EXACT", demand_qty=demand
                )
            )
            continue

        # 规格/分类替代：同分类或规格关键词命中，且非同料号
        if not (category_id or specification or keyword):
            continue
        same_cat = (
            category_id
            and mat
            and mat.category_id
            and int(mat.category_id) == int(category_id)
        )
        spec_hit = False
        if specification and mat and mat.specification:
            spec_hit = specification.lower() in (mat.specification or "").lower()
        name_hit = False
        if keyword:
            blob = f"{stock.material_code} {stock.material_name} {getattr(mat, 'specification', '') or ''}"
            name_hit = keyword.lower() in blob.lower()
        if same_cat or spec_hit or name_hit:
            # 精确同料已在上面处理；此处排除同 material_id
            if material_id and stock.material_id == material_id:
                continue
            if material_code and stock.material_code == material_code:
                continue
            alts.append(
                _candidate_payload(
                    stock, mat, stale_meta, match_type="SPEC_ALT", demand_qty=demand
                )
            )

    exact.sort(key=lambda x: (-x["aging_days"], x["material_code"]))
    alts.sort(key=lambda x: (-x["aging_days"], x["material_code"]))
    return exact, alts


def match_candidates(
    db: Session,
    tenant_id: int,
    items: List[Dict[str, Any]],
    *,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    return check_slow_moving_reuse_candidates(
        db, tenant_id, items, as_of=as_of
    )


def _lock_stock(
    db: Session,
    tenant_id: int,
    stock_id: int,
    quantity: Decimal,
    *,
    project_id: Optional[int],
    actor_id: int,
    remark: str,
) -> tuple:
    stock = (
        db.query(MaterialStock)
        .filter_by(id=stock_id, tenant_id=tenant_id)
        .with_for_update()
        .first()
    )
    if not stock:
        raise ValueError("库存记录不存在")
    avail = _available(stock)
    if quantity <= 0:
        raise ValueError("预留数量须大于 0")
    if avail < quantity:
        raise ValueError(f"可用库存不足: 需要 {quantity}, 可用 {avail}")

    stock.reserved_quantity = _qty(stock.reserved_quantity) + quantity
    stock.available_quantity = avail - quantity
    reservation_no = (
        f"SRU-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{stock.material_id}"
    )
    reservation = MaterialReservation(
        tenant_id=tenant_id,
        reservation_no=reservation_no,
        material_id=stock.material_id,
        stock_id=stock.id,
        reserved_quantity=quantity,
        used_quantity=Decimal("0"),
        remaining_quantity=quantity,
        project_id=project_id,
        reservation_date=datetime.utcnow(),
        status="ACTIVE",
        created_by=actor_id,
        remark=remark[:500] if remark else "呆滞料优先领用",
    )
    db.add(reservation)
    db.flush()
    return stock, reservation

