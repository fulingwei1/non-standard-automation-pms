"""跌价准备测算底稿生成、确认锁定与 CSV 导出。"""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.inventory_aging_impairment import (
    InvAgingLine,
    InvAgingWorksheet,
    InvStaleItem,
)
from app.services.inventory_aging_impairment.aging import build_stock_lines
from app.services.inventory_aging_impairment.audit import write_audit
from app.services.inventory_aging_impairment.rules import (
    DISPOSAL_ADVICE,
    digest,
    money,
    period_bounds,
    to_date,
)
from app.services.inventory_aging_impairment.serialize import (
    LOCKED,
    dec,
    serialize_line,
    serialize_stale,
    serialize_worksheet,
)

# 供端点与测试从 worksheet 命名空间复用
__all__ = [
    "LOCKED",
    "assert_mutable",
    "confirm_worksheet",
    "create_worksheet",
    "export_csv",
    "get_worksheet",
    "list_stale_items",
    "list_worksheets",
    "parse_as_of",
    "serialize_line",
    "serialize_stale",
    "serialize_worksheet",
    "update_stale_disposal",
]


def _line_payload(line: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "material_code": line["material_code"],
        "batch_number": line.get("batch_number") or "",
        "location": line.get("location") or "",
        "inventory_class": line["inventory_class"],
        "aging_bucket": line["aging_bucket"],
        "aging_days": line["aging_days"],
        "book_cost": str(money(line["book_cost"])),
        "rate": str(line["rate"]),
        "provision": str(money(line["provision"])),
        "net_amount": str(money(line["net_amount"])),
        "nrv": dec(line.get("nrv")) if line.get("nrv") is not None else None,
        "is_stale": bool(line.get("is_stale")),
    }


def next_version(db: Session, tenant_id: int, period: str) -> int:
    current = (
        db.query(InvAgingWorksheet.version)
        .filter_by(tenant_id=tenant_id, period=period)
        .order_by(InvAgingWorksheet.version.desc())
        .first()
    )
    return (current[0] if current else 0) + 1


def create_worksheet(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    period: str,
    as_of_date: Optional[date] = None,
    nrv_by_code: Optional[Dict[str, Any]] = None,
    hints: Optional[Dict[str, Dict[str, Any]]] = None,
    note: str = "",
    request_id: Optional[str] = None,
) -> InvAgingWorksheet:
    _, month_end = period_bounds(period)
    as_of = as_of_date or month_end
    nrv_map = {
        k: money(v) for k, v in (nrv_by_code or {}).items() if v is not None
    }
    lines = build_stock_lines(
        db, tenant_id, as_of, nrv_by_code=nrv_map, hints=hints
    )
    total_book = money(sum((ln["book_cost"] for ln in lines), Decimal("0")))
    total_prov = money(sum((ln["provision"] for ln in lines), Decimal("0")))
    total_net = money(total_book - total_prov)
    stale_lines = [ln for ln in lines if ln["is_stale"]]
    fp = digest([_line_payload(ln) for ln in lines])
    version = next_version(db, tenant_id, period)

    ws = InvAgingWorksheet(
        tenant_id=tenant_id,
        period=period,
        version=version,
        as_of_date=as_of,
        status="DRAFT",
        maker_id=actor_id,
        fingerprint=fp,
        total_book_cost=total_book,
        total_provision=total_prov,
        total_net=total_net,
        line_count=len(lines),
        stale_count=len(stale_lines),
        note=(note or "")[:600],
    )
    db.add(ws)
    db.flush()

    for ln in lines:
        db.add(
            InvAgingLine(
                tenant_id=tenant_id,
                worksheet_id=ws.id,
                material_id=ln.get("material_id"),
                material_code=ln["material_code"],
                material_name=ln["material_name"],
                inventory_class=ln["inventory_class"],
                location=ln.get("location") or "",
                batch_number=ln.get("batch_number") or "",
                quantity=ln["quantity"],
                unit_cost=ln["unit_cost"],
                book_cost=ln["book_cost"],
                nrv=ln.get("nrv"),
                inbound_date=ln.get("inbound_date"),
                last_issue_date=ln.get("last_issue_date"),
                aging_days=ln["aging_days"],
                aging_bucket=ln["aging_bucket"],
                rate=ln["rate"],
                method=ln["method"],
                provision=ln["provision"],
                net_amount=ln["net_amount"],
                is_stale=bool(ln.get("is_stale")),
                stale_reason=ln.get("stale_reason") or "",
                disposal_advice=ln.get("disposal_advice") or "",
            )
        )

    for ln in stale_lines:
        existing = (
            db.query(InvStaleItem)
            .filter_by(
                tenant_id=tenant_id,
                material_code=ln["material_code"],
                location=ln.get("location") or "",
                batch_number=ln.get("batch_number") or "",
                period=period,
            )
            .first()
        )
        if existing and existing.status not in {"DONE", "CANCELLED"}:
            existing.worksheet_id = ws.id
            existing.quantity = ln["quantity"]
            existing.book_cost = ln["book_cost"]
            existing.aging_days = ln["aging_days"]
            existing.aging_bucket = ln["aging_bucket"]
            existing.stale_reason = ln["stale_reason"]
            existing.disposal_advice = ln["disposal_advice"]
            continue
        db.add(
            InvStaleItem(
                tenant_id=tenant_id,
                period=period,
                worksheet_id=ws.id,
                material_id=ln.get("material_id"),
                material_code=ln["material_code"],
                material_name=ln["material_name"],
                inventory_class=ln["inventory_class"],
                location=ln.get("location") or "",
                batch_number=ln.get("batch_number") or "",
                quantity=ln["quantity"],
                book_cost=ln["book_cost"],
                aging_days=ln["aging_days"],
                aging_bucket=ln["aging_bucket"],
                stale_reason=ln["stale_reason"],
                disposal_advice=ln["disposal_advice"],
                status="OPEN",
            )
        )

    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="CREATE_WORKSHEET",
        target_type="worksheet",
        target_id=ws.id,
        detail={"period": period, "version": version, "fingerprint": fp},
        request_id=request_id or str(uuid4()),
    )
    db.flush()
    return ws


def get_worksheet(
    db: Session, tenant_id: int, worksheet_id: int
) -> InvAgingWorksheet:
    ws = (
        db.query(InvAgingWorksheet)
        .filter_by(id=worksheet_id, tenant_id=tenant_id)
        .first()
    )
    if not ws:
        raise ValueError("底稿不存在")
    return ws


def confirm_worksheet(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    worksheet_id: int,
    request_id: Optional[str] = None,
) -> InvAgingWorksheet:
    ws = (
        db.query(InvAgingWorksheet)
        .filter_by(id=worksheet_id, tenant_id=tenant_id)
        .with_for_update()
        .first()
    )
    if not ws:
        raise ValueError("底稿不存在")
    if ws.status in LOCKED:
        raise ValueError("底稿已确认锁定，不可再次变更")
    if ws.status != "DRAFT":
        raise ValueError("仅草稿底稿可确认")
    ws.status = "CONFIRMED"
    ws.reviewer_id = actor_id
    ws.confirmed_at = datetime.utcnow()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="CONFIRM_WORKSHEET",
        target_type="worksheet",
        target_id=ws.id,
        detail={"period": ws.period, "version": ws.version, "status": ws.status},
        request_id=request_id or str(uuid4()),
    )
    db.flush()
    return ws


def assert_mutable(ws: InvAgingWorksheet) -> None:
    if ws.status in LOCKED:
        raise ValueError("底稿已锁定，禁止修改")


def export_csv(db: Session, tenant_id: int, worksheet_id: int) -> str:
    ws = get_worksheet(db, tenant_id, worksheet_id)
    lines = (
        db.query(InvAgingLine)
        .filter_by(worksheet_id=ws.id, tenant_id=tenant_id)
        .order_by(InvAgingLine.id)
        .all()
    )
    io = StringIO()
    writer = csv.writer(io)
    writer.writerow(
        [
            "period",
            "version",
            "material_code",
            "material_name",
            "inventory_class",
            "location",
            "batch_number",
            "quantity",
            "unit_cost",
            "book_cost",
            "nrv",
            "aging_days",
            "aging_bucket",
            "rate",
            "method",
            "provision",
            "net_amount",
            "is_stale",
            "stale_reason",
            "disposal_advice",
        ]
    )
    for ln in lines:
        writer.writerow(
            [
                ws.period,
                ws.version,
                ln.material_code,
                ln.material_name,
                ln.inventory_class,
                ln.location,
                ln.batch_number,
                str(ln.quantity),
                dec(ln.unit_cost),
                dec(ln.book_cost),
                dec(ln.nrv) if ln.nrv is not None else "",
                ln.aging_days,
                ln.aging_bucket,
                str(ln.rate),
                ln.method,
                dec(ln.provision),
                dec(ln.net_amount),
                "Y" if ln.is_stale else "N",
                ln.stale_reason,
                ln.disposal_advice,
            ]
        )
    return io.getvalue()


def list_worksheets(
    db: Session, tenant_id: int, period: Optional[str] = None
) -> List[InvAgingWorksheet]:
    q = db.query(InvAgingWorksheet).filter_by(tenant_id=tenant_id)
    if period:
        period_bounds(period)
        q = q.filter_by(period=period)
    return q.order_by(
        InvAgingWorksheet.period.desc(), InvAgingWorksheet.version.desc()
    ).all()


def list_stale_items(
    db: Session,
    tenant_id: int,
    *,
    period: Optional[str] = None,
    status: Optional[str] = None,
) -> List[InvStaleItem]:
    q = db.query(InvStaleItem).filter_by(tenant_id=tenant_id)
    if period:
        q = q.filter_by(period=period)
    if status:
        q = q.filter_by(status=status)
    return q.order_by(InvStaleItem.aging_days.desc(), InvStaleItem.id).all()


def update_stale_disposal(
    db: Session,
    *,
    tenant_id: int,
    actor_id: int,
    item_id: int,
    status: Optional[str] = None,
    disposal_advice: Optional[str] = None,
    note: Optional[str] = None,
    request_id: Optional[str] = None,
) -> InvStaleItem:
    item = (
        db.query(InvStaleItem)
        .filter_by(id=item_id, tenant_id=tenant_id)
        .with_for_update()
        .first()
    )
    if not item:
        raise ValueError("呆滞料记录不存在")
    if status:
        if status not in {"OPEN", "IN_PROGRESS", "DONE", "CANCELLED"}:
            raise ValueError("无效的处置状态")
        item.status = status
    if disposal_advice:
        if disposal_advice not in DISPOSAL_ADVICE:
            raise ValueError("无效的处置建议")
        item.disposal_advice = disposal_advice
    if note is not None:
        item.note = note[:600]
    item.owner_id = actor_id
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="UPDATE_STALE",
        target_type="stale_item",
        target_id=item.id,
        detail={
            "status": item.status,
            "disposal_advice": item.disposal_advice,
            "note": item.note,
        },
        request_id=request_id or str(uuid4()),
    )
    db.flush()
    return item


def parse_as_of(value: Optional[str], period: str) -> date:
    if value:
        d = to_date(value)
        if not d:
            raise ValueError("截止日期格式无效")
        return d
    _, end = period_bounds(period)
    return end
