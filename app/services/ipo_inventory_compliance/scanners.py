# -*- coding: utf-8 -*-
"""发出商品 / 呆滞库龄 / 项目异常耗用扫描（只读运营表）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Set, Tuple

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.assembly_shipping import ShipmentOrder
from app.models.business_support.delivery import DeliveryOrder
from app.models.cross_project_transfer_bridge import CrossProjectTransferOrder
from app.models.inventory_tracking import MaterialStock
from app.models.material import BomHeader, BomItem
from app.models.production.material import MaterialRequisition, MaterialRequisitionItem
from app.models.project import Project
from app.services.ipo_inventory_compliance.constants import (
    CATEGORY_CROSS_PROJECT,
    CATEGORY_IN_TRANSIT,
    CATEGORY_ORPHAN_ISSUE,
    CATEGORY_OVER_BOM,
    CATEGORY_POST_CLOSE_ISSUE,
    CATEGORY_SHIPPED_OVERDUE,
    CATEGORY_STALE_STOCK,
    CLOSED_PROJECT_STAGES,
    DELIVERY_OPEN_STATUSES,
    ISSUE_ACTIVE_STATUSES,
    SHIPPED_OPEN_STATUSES,
    aging_bucket,
    aging_days,
    impairment_hint,
    money,
    qty,
    rate_value,
    to_date,
)


def _final_accepted_project_ids(
    db: Session, tenant_id: int, as_of: date
) -> Set[int]:
    """已终验通过的项目集合。"""
    rows = (
        db.query(AcceptanceOrder.project_id)
        .filter(
            AcceptanceOrder.tenant_id == tenant_id,
            AcceptanceOrder.acceptance_type == "FINAL",
            AcceptanceOrder.project_id.isnot(None),
        )
        .filter(
            (AcceptanceOrder.is_officially_completed.is_(True))
            | (AcceptanceOrder.overall_result == "PASSED")
            | (AcceptanceOrder.status == "PASSED")
            | (AcceptanceOrder.customer_signed_at.isnot(None))
        )
        .all()
    )
    # as_of 仅用于语义一致性；终验完成时间若晚于 as_of 仍视为已验收（保守）
    _ = as_of
    return {r[0] for r in rows if r[0] is not None}


def scan_shipped_goods(
    db: Session,
    tenant_id: int,
    as_of: date,
    overdue_days: int,
) -> List[Dict[str, Any]]:
    """识别已发货/已签收但尚未终验的发出商品。"""
    accepted = _final_accepted_project_ids(db, tenant_id, as_of)
    findings: List[Dict[str, Any]] = []

    shipments = (
        db.query(ShipmentOrder)
        .filter(
            ShipmentOrder.tenant_id == tenant_id,
            ShipmentOrder.status.in_(SHIPPED_OPEN_STATUSES),
        )
        .all()
    )
    project_ids = {s.project_id for s in shipments if s.project_id}
    projects = {}
    if project_ids:
        projects = {
            p.id: p
            for p in db.query(Project)
            .filter(Project.tenant_id == tenant_id, Project.id.in_(project_ids))
            .all()
        }

    for ship in shipments:
        if ship.project_id in accepted:
            continue
        project = projects.get(ship.project_id)
        start = to_date(ship.signed_at) or to_date(ship.ship_date) or as_of
        days = aging_days(start, as_of)
        bucket = aging_bucket(days)
        is_red = days >= overdue_days
        amount = money(0)
        title = (
            f"发出商品未终验 {ship.shipment_no}"
            + (f" / {project.project_code}" if project else "")
        )
        findings.append(
            {
                "category": CATEGORY_SHIPPED_OVERDUE,
                "aging_bucket": bucket,
                "project_id": ship.project_id,
                "customer_id": getattr(project, "customer_id", None) if project else None,
                "material_id": None,
                "ref_type": "shipment_order",
                "ref_id": ship.id,
                "ref_no": ship.shipment_no,
                "title": title,
                "project_code": getattr(project, "project_code", None) if project else None,
                "customer_name": None,
                "material_code": None,
                "material_name": None,
                "qty": None,
                "amount": amount,
                "aging_days": days,
                "is_red_flag": is_red,
                "impairment_hint": impairment_hint(amount, bucket) if is_red else money(0),
                "detail": (
                    f"status={ship.status}; ship_date={ship.ship_date}; "
                    f"signed_at={ship.signed_at}; aging_days={days}"
                ),
            }
        )

    deliveries = (
        db.query(DeliveryOrder)
        .filter(
            DeliveryOrder.tenant_id == tenant_id,
            DeliveryOrder.delivery_status.in_(DELIVERY_OPEN_STATUSES),
        )
        .all()
    )
    d_project_ids = {d.project_id for d in deliveries if getattr(d, "project_id", None)}
    if d_project_ids - set(projects.keys()):
        extra = (
            db.query(Project)
            .filter(
                Project.tenant_id == tenant_id,
                Project.id.in_(d_project_ids - set(projects.keys())),
            )
            .all()
        )
        for p in extra:
            projects[p.id] = p

    for delivery in deliveries:
        pid = getattr(delivery, "project_id", None)
        if pid in accepted:
            continue
        project = projects.get(pid) if pid else None
        start = (
            to_date(getattr(delivery, "receive_date", None))
            or to_date(getattr(delivery, "ship_date", None))
            or as_of
        )
        days = aging_days(start, as_of)
        bucket = aging_bucket(days)
        is_red = days >= overdue_days
        amount = money(getattr(delivery, "delivery_amount", 0) or 0)
        findings.append(
            {
                "category": CATEGORY_SHIPPED_OVERDUE,
                "aging_bucket": bucket,
                "project_id": pid,
                "customer_id": getattr(delivery, "customer_id", None),
                "material_id": None,
                "ref_type": "delivery_order",
                "ref_id": delivery.id,
                "ref_no": getattr(delivery, "delivery_no", None)
                or getattr(delivery, "order_no", None),
                "title": f"发货单未终验 {getattr(delivery, 'delivery_no', delivery.id)}",
                "project_code": getattr(project, "project_code", None) if project else None,
                "customer_name": getattr(delivery, "customer_name", None),
                "material_code": None,
                "material_name": None,
                "qty": None,
                "amount": amount,
                "aging_days": days,
                "is_red_flag": is_red,
                "impairment_hint": impairment_hint(amount, bucket) if is_red else money(0),
                "detail": (
                    f"status={delivery.delivery_status}; ship_date={getattr(delivery, 'ship_date', None)}; "
                    f"receive_date={getattr(delivery, 'receive_date', None)}; aging_days={days}"
                ),
            }
        )
    return findings


def scan_stale_and_in_transit(
    db: Session,
    tenant_id: int,
    as_of: date,
    stale_days_180: int,
    stale_days_365: int,
) -> Tuple[List[Dict[str, Any]], Decimal, Decimal]:
    """物料维度库龄与呆滞识别；返回 (findings, stale_amount, total_amount)。"""
    stocks = (
        db.query(MaterialStock)
        .filter(
            MaterialStock.tenant_id == tenant_id,
            MaterialStock.quantity > 0,
        )
        .all()
    )
    findings: List[Dict[str, Any]] = []
    stale_amount = money(0)
    total_amount = money(0)

    for stock in stocks:
        book = money(stock.total_value or 0)
        if book == 0 and stock.unit_price and stock.quantity:
            book = money(Decimal(str(stock.unit_price)) * Decimal(str(stock.quantity)))
        total_amount = money(total_amount + book)

        inbound = to_date(stock.last_in_date) or to_date(stock.production_date)
        last_out = to_date(stock.last_out_date)
        days = aging_days(inbound, as_of)
        bucket = aging_bucket(days)
        no_move_days = aging_days(last_out or inbound, as_of)

        is_in_transit = (stock.location or "").upper() in {
            "IN_TRANSIT",
            "TRANSIT",
            "在途",
        } or (stock.status or "").upper() == "IN_TRANSIT"

        if is_in_transit:
            findings.append(
                {
                    "category": CATEGORY_IN_TRANSIT,
                    "aging_bucket": bucket,
                    "project_id": None,
                    "customer_id": None,
                    "material_id": stock.material_id,
                    "ref_type": "material_stock",
                    "ref_id": stock.id,
                    "ref_no": stock.material_code,
                    "title": f"在途存货 {stock.material_code}",
                    "project_code": None,
                    "customer_name": None,
                    "material_code": stock.material_code,
                    "material_name": stock.material_name,
                    "qty": qty(stock.quantity),
                    "amount": book,
                    "aging_days": days,
                    "is_red_flag": days >= stale_days_180,
                    "impairment_hint": impairment_hint(book, bucket)
                    if days >= stale_days_180
                    else money(0),
                    "detail": f"location={stock.location}; aging_days={days}",
                }
            )
            continue

        if no_move_days >= stale_days_180:
            is_red = no_move_days >= stale_days_365
            stale_amount = money(stale_amount + book)
            findings.append(
                {
                    "category": CATEGORY_STALE_STOCK,
                    "aging_bucket": bucket,
                    "project_id": None,
                    "customer_id": None,
                    "material_id": stock.material_id,
                    "ref_type": "material_stock",
                    "ref_id": stock.id,
                    "ref_no": stock.material_code,
                    "title": f"呆滞存货 {stock.material_code}",
                    "project_code": None,
                    "customer_name": None,
                    "material_code": stock.material_code,
                    "material_name": stock.material_name,
                    "qty": qty(stock.quantity),
                    "amount": book,
                    "aging_days": no_move_days,
                    "is_red_flag": is_red,
                    "impairment_hint": impairment_hint(book, bucket),
                    "detail": (
                        f"no_move_days={no_move_days}; last_out={last_out}; "
                        f"threshold_180={stale_days_180}; threshold_365={stale_days_365}"
                    ),
                }
            )
    return findings, stale_amount, total_amount


def _bom_qty_by_project_material(
    db: Session, tenant_id: int, project_id: int
) -> Dict[int, Decimal]:
    headers = (
        db.query(BomHeader)
        .filter(
            BomHeader.tenant_id == tenant_id,
            BomHeader.project_id == project_id,
        )
        .all()
    )
    if not headers:
        return {}
    header_ids = [h.id for h in headers]
    items = (
        db.query(BomItem)
        .filter(
            BomItem.tenant_id == tenant_id,
            BomItem.bom_id.in_(header_ids),
        )
        .all()
    )
    result: Dict[int, Decimal] = {}
    for item in items:
        mid = item.material_id
        if mid is None:
            continue
        result[mid] = qty(result.get(mid, 0) + qty(item.quantity))
    return result


def scan_abnormal_consumption(
    db: Session,
    tenant_id: int,
    as_of: date,
    over_bom_pct: Decimal,
) -> List[Dict[str, Any]]:
    """四类项目异常耗用扫描。"""
    _ = as_of
    findings: List[Dict[str, Any]] = []
    threshold = rate_value(over_bom_pct)

    requisitions = (
        db.query(MaterialRequisition)
        .filter(
            MaterialRequisition.tenant_id == tenant_id,
            MaterialRequisition.status.in_(ISSUE_ACTIVE_STATUSES),
        )
        .all()
    )
    req_ids = [r.id for r in requisitions]
    items_by_req: Dict[int, List[MaterialRequisitionItem]] = {rid: [] for rid in req_ids}
    if req_ids:
        lines = (
            db.query(MaterialRequisitionItem)
            .filter(
                MaterialRequisitionItem.tenant_id == tenant_id,
                MaterialRequisitionItem.requisition_id.in_(req_ids),
            )
            .all()
        )
        for line in lines:
            items_by_req.setdefault(line.requisition_id, []).append(line)

    project_ids = {r.project_id for r in requisitions if r.project_id}
    projects = {}
    if project_ids:
        projects = {
            p.id: p
            for p in db.query(Project)
            .filter(Project.tenant_id == tenant_id, Project.id.in_(project_ids))
            .all()
        }
    accepted = _final_accepted_project_ids(db, tenant_id, as_of)
    bom_cache: Dict[int, Dict[int, Decimal]] = {}
    issued_by_pm: Dict[Tuple[int, int], Decimal] = {}

    for req in requisitions:
        project = projects.get(req.project_id) if req.project_id else None
        project_code = getattr(project, "project_code", None) if project else None
        stage = getattr(project, "stage", None) if project else None

        # 2) 无项目归属或未关联工单的挂账领料
        if req.project_id is None or req.work_order_id is None:
            for line in items_by_req.get(req.id, []):
                findings.append(
                    {
                        "category": CATEGORY_ORPHAN_ISSUE,
                        "aging_bucket": None,
                        "project_id": req.project_id,
                        "customer_id": None,
                        "material_id": line.material_id,
                        "ref_type": "material_requisition",
                        "ref_id": req.id,
                        "ref_no": req.requisition_no,
                        "title": f"挂账领料 {req.requisition_no}",
                        "project_code": project_code,
                        "customer_name": None,
                        "material_code": None,
                        "material_name": None,
                        "qty": qty(line.issued_qty or line.request_qty),
                        "amount": money(0),
                        "aging_days": None,
                        "is_red_flag": True,
                        "impairment_hint": None,
                        "detail": (
                            f"project_id={req.project_id}; work_order_id={req.work_order_id}"
                        ),
                    }
                )

        # 3) 终验/结项后仍向该项目领料
        closed = (
            (req.project_id in accepted)
            or (stage in CLOSED_PROJECT_STAGES if stage else False)
        )
        if closed and not req.exception_type:
            for line in items_by_req.get(req.id, []):
                findings.append(
                    {
                        "category": CATEGORY_POST_CLOSE_ISSUE,
                        "aging_bucket": None,
                        "project_id": req.project_id,
                        "customer_id": None,
                        "material_id": line.material_id,
                        "ref_type": "material_requisition",
                        "ref_id": req.id,
                        "ref_no": req.requisition_no,
                        "title": f"结项后领料 {req.requisition_no}",
                        "project_code": project_code,
                        "customer_name": None,
                        "material_code": None,
                        "material_name": None,
                        "qty": qty(line.issued_qty or line.request_qty),
                        "amount": money(0),
                        "aging_days": None,
                        "is_red_flag": True,
                        "impairment_hint": None,
                        "detail": (
                            f"stage={stage}; exception_type={req.exception_type}; "
                            "售后领料须走例外通道，禁止混入项目成本/COGS"
                        ),
                    }
                )

        if req.project_id:
            for line in items_by_req.get(req.id, []):
                key = (req.project_id, line.material_id)
                issued_by_pm[key] = qty(
                    issued_by_pm.get(key, 0) + qty(line.issued_qty or line.request_qty)
                )

    # 1) 实际领料超 BOM 预算
    for (project_id, material_id), issued in issued_by_pm.items():
        if project_id not in bom_cache:
            bom_cache[project_id] = _bom_qty_by_project_material(db, tenant_id, project_id)
        bom_qty = bom_cache[project_id].get(material_id)
        if bom_qty is None or bom_qty <= 0:
            continue
        over_pct = rate_value((issued - bom_qty) / bom_qty) if issued > bom_qty else rate_value(0)
        if over_pct > threshold:
            project = projects.get(project_id)
            findings.append(
                {
                    "category": CATEGORY_OVER_BOM,
                    "aging_bucket": None,
                    "project_id": project_id,
                    "customer_id": None,
                    "material_id": material_id,
                    "ref_type": "bom_vs_issue",
                    "ref_id": project_id,
                    "ref_no": getattr(project, "project_code", None) if project else None,
                    "title": f"超BOM领料 material={material_id}",
                    "project_code": getattr(project, "project_code", None) if project else None,
                    "customer_name": None,
                    "material_code": None,
                    "material_name": None,
                    "qty": issued,
                    "amount": money(0),
                    "aging_days": None,
                    "is_red_flag": True,
                    "impairment_hint": None,
                    "detail": (
                        f"issued={issued}; bom_qty={bom_qty}; over_pct={over_pct}; "
                        f"threshold={threshold}"
                    ),
                }
            )

    # 4) 跨项目异常调拨
    transfers = (
        db.query(CrossProjectTransferOrder)
        .filter(
            CrossProjectTransferOrder.tenant_id == tenant_id,
            CrossProjectTransferOrder.status.in_(("APPROVED", "EXECUTED", "PENDING")),
        )
        .all()
    )
    for tr in transfers:
        findings.append(
            {
                "category": CATEGORY_CROSS_PROJECT,
                "aging_bucket": None,
                "project_id": tr.from_project_id,
                "customer_id": None,
                "material_id": tr.material_id,
                "ref_type": "cpt_transfer_order",
                "ref_id": tr.id,
                "ref_no": tr.transfer_no,
                "title": f"跨项目调拨 {tr.transfer_no}",
                "project_code": None,
                "customer_name": None,
                "material_code": tr.material_code,
                "material_name": tr.material_name,
                "qty": qty(tr.quantity),
                "amount": money(tr.amount),
                "aging_days": None,
                "is_red_flag": (tr.impact_level or "").upper() in ("WARN", "BLOCK")
                or True,
                "impairment_hint": None,
                "detail": (
                    f"from={tr.from_project_id}; to={tr.to_project_id}; "
                    f"status={tr.status}; impact={tr.impact_level}"
                ),
            }
        )

    return findings
