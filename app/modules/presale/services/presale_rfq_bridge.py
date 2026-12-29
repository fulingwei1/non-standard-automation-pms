"""售前待询价物料 ↔ 采购询比价（ppf_rfqs）桥接。

复用既有 ppf_rfqs 台账，不另造平行询价表。
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import PpfQuote, PpfRfq
from app.models.user import User
from app.modules.presale.services.project_library import (
    allowed,
    require_ticket,
    tenant,
)
from app.services.procurement_price_fairness.helpers import money, unit_price


SOURCE_PRESALE = "PRESALE"
PENDING_LABEL = "待询价"
# 核价行中非物料 kind（人工/服务）；BOM source_type（如 PURCHASE）视为物料
NON_MATERIAL_KINDS = frozenset({"labor", "service", "LABOR", "SERVICE"})


class PendingLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    line_index: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="件", min_length=1, max_length=20)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    specification: str = Field(default="", max_length=500)
    material_code: str = Field(default="", max_length=50)
    station_group: str = Field(default="", max_length=100)
    estimated_amount: Decimal = Field(default=Decimal(0), ge=0)
    cost_line_key: str = Field(min_length=1, max_length=120)
    # 前端 pendingInquiry 回传字段；兼容保留，不参与业务逻辑
    price_status: Optional[str] = Field(default=None, max_length=40)


class CreatePresaleRfqsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[PendingLine] = Field(min_length=1, max_length=50)
    solution_id: int | None = Field(default=None, gt=0)
    remark: str = Field(default="", max_length=500)


class ApplyRfqRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rfq_id: int = Field(gt=0)


def cost_line_key(
    *,
    name: str,
    unit: str,
    specification: str = "",
    material_code: str = "",
    station_group: str = "",
    line_index: int | None = None,
) -> str:
    """生成核价行稳定键，便于 RFQ 回填对齐。"""
    raw = "|".join(
        [
            (material_code or "").strip().upper(),
            (name or "").strip(),
            (specification or "").strip(),
            (unit or "").strip(),
            (station_group or "").strip(),
            "" if line_index is None else str(line_index),
        ]
    )
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
    return f"CL-{digest}"


def is_pending_inquiry(line: dict) -> bool:
    """既无有效采购价、又无有效标准成本的物料行。

    plan.materials 中的 kind 可能是核价 kind（material/CONCEPT）或 BOM
    source_type（默认 PURCHASE）；仅排除明确的人工/服务行。
    """
    kind = line.get("kind")
    if kind and kind in NON_MATERIAL_KINDS:
        return False
    if line.get("unit_cost") not in (None, "", 0, "0"):
        source = line.get("source")
        if source in ("purchase", "standard", "rfq"):
            return False
        # 已有工程估算单价，不算待询价
        if source == "estimate" and line.get("unit_cost"):
            return False
    if line.get("purchase") or line.get("standard"):
        return False
    if line.get("price_status") == PENDING_LABEL:
        return True
    source = line.get("source")
    return source in (None, "", "estimate") and not line.get("unit_cost")


def collect_pending_from_plan(plan: dict) -> List[dict]:
    materials = list(plan.get("materials") or [])
    pending = []
    for idx, line in enumerate(materials):
        if not is_pending_inquiry(line):
            continue
        code = (line.get("code") or line.get("material_code") or "").strip()
        if not code:
            code = f"TMP-{idx + 1:03d}"
        key = cost_line_key(
            name=line.get("name") or "",
            unit=line.get("unit") or "件",
            specification=line.get("specification") or "",
            material_code=code,
            station_group=line.get("group") or line.get("station_group") or "",
            line_index=idx,
        )
        pending.append(
            dict(
                line_index=idx,
                name=line.get("name") or "",
                unit=line.get("unit") or "件",
                quantity=str(line.get("quantity") or 1),
                specification=line.get("specification") or "",
                material_code=code,
                station_group=line.get("group") or line.get("station_group") or "",
                estimated_amount="0",
                cost_line_key=key,
                price_status=PENDING_LABEL,
            )
        )
    return pending


def _require_perm(db: Session, user: User, code: str) -> None:
    if not allowed(db, user, code):
        raise HTTPException(403, f"缺少权限 {code}")


def _next_rfq_no(db: Session, tenant_id: Optional[int]) -> str:
    """按租户+时间戳生成唯一 RFQ 编号；同秒内递增后缀防撞。"""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    base = f"RFQ{stamp}"
    existing = {
        row[0]
        for row in db.query(PpfRfq.rfq_no)
        .filter(
            PpfRfq.tenant_id == tenant_id,
            PpfRfq.rfq_no.like(f"{base}%"),
        )
        .all()
    }
    if base not in existing:
        return base
    seq = 1
    while f"{base}-{seq}" in existing:
        seq += 1
    return f"{base}-{seq}"


def create_rfqs_for_ticket(
    db: Session,
    user: User,
    ticket_id: int,
    body: CreatePresaleRfqsRequest,
) -> List[dict]:
    """为一键勾选的待询价行创建/复用 ppf_rfqs。"""
    _require_perm(db, user, "presale:rfq:request")
    ticket = require_ticket(db, user, ticket_id)
    tid = user.tenant_id
    created = []
    for line in body.lines:
        existing = (
            db.query(PpfRfq)
            .filter(
                tenant(PpfRfq, user),
                PpfRfq.presale_ticket_id == ticket.id,
                PpfRfq.cost_line_key == line.cost_line_key,
                PpfRfq.status.notin_(("CANCELLED",)),
            )
            .order_by(PpfRfq.id.desc())
            .first()
        )
        if existing:
            created.append(_serialize_rfq(db, existing, reused=True))
            continue
        code = (line.material_code or "").strip() or f"TMP-{line.line_index + 1:03d}"
        rfq = PpfRfq(
            tenant_id=tid,
            rfq_no=_next_rfq_no(db, tid),
            project_id=ticket.project_id,
            material_code=code[:50],
            material_name=line.name[:200],
            specification=(line.specification or "")[:500],
            quantity=unit_price(line.quantity),
            estimated_amount=money(line.estimated_amount),
            status="DRAFT",
            created_by=user.id,
            presale_ticket_id=ticket.id,
            presale_solution_id=body.solution_id,
            cost_line_key=line.cost_line_key,
            source_type=SOURCE_PRESALE,
            remark=(body.remark or f"售前工单#{ticket.id} 待询价")[:500],
        )
        db.add(rfq)
        db.flush()
        created.append(_serialize_rfq(db, rfq, reused=False))
    db.commit()
    for item in created:
        if item.get("id"):
            row = db.query(PpfRfq).filter(PpfRfq.id == item["id"]).first()
            if row:
                db.refresh(row)
    return created


def list_ticket_rfqs(db: Session, user: User, ticket_id: int) -> List[dict]:
    _require_perm(db, user, "presale:rfq:read")
    ticket = require_ticket(db, user, ticket_id)
    rows = (
        db.query(PpfRfq)
        .filter(tenant(PpfRfq, user), PpfRfq.presale_ticket_id == ticket.id)
        .order_by(PpfRfq.id.desc())
        .all()
    )
    return [_serialize_rfq(db, r) for r in rows]


def apply_awarded_quote(
    db: Session,
    user: User,
    ticket_id: int,
    rfq_id: int,
) -> dict:
    """将定标供应商报价回填为核价可用证据行。"""
    _require_perm(db, user, "presale:rfq:apply")
    ticket = require_ticket(db, user, ticket_id)
    rfq = (
        db.query(PpfRfq)
        .filter(
            PpfRfq.id == rfq_id,
            tenant(PpfRfq, user),
            PpfRfq.presale_ticket_id == ticket.id,
        )
        .first()
    )
    if not rfq:
        raise HTTPException(404, "询比价单不存在或不属于本工单")
    if rfq.status != "AWARDED" or rfq.award_unit_price is None:
        raise ValueError("询比价单尚未定标，无法回填")
    quote = None
    if rfq.awarded_quote_id:
        quote = (
            db.query(PpfQuote)
            .filter(
                PpfQuote.id == rfq.awarded_quote_id,
                PpfQuote.rfq_id == rfq.id,
                tenant(PpfQuote, user),
            )
            .first()
        )
    valid_until = rfq.quote_valid_until or (quote.valid_until if quote else None)
    if valid_until is None and quote and quote.quoted_at:
        # 默认 90 天有效，写入 RFQ 便于 recheck_price
        valid_until = quote.quoted_at + timedelta(days=90)
        rfq.quote_valid_until = valid_until
        db.flush()
    if valid_until and valid_until < date.today():
        raise ValueError("定标报价已过期，请重新询价后再回填")
    return {
        "cost_line": {
            "name": rfq.material_name,
            "unit": "件",
            "source": "rfq",
            "source_id": rfq.id,
            "unit_cost": str(rfq.award_unit_price),
            "specification": rfq.specification or "",
            "category": "材料",
            "station_group": "",
            "cost_line_key": rfq.cost_line_key,
            "reason": "",
        },
        "evidence": {
            "source": "rfq",
            "rfq_id": rfq.id,
            "rfq_no": rfq.rfq_no,
            "supplier_name": quote.supplier_name if quote else None,
            "quoted_at": quote.quoted_at.isoformat()
            if quote and quote.quoted_at
            else None,
            "valid_until": valid_until.isoformat() if valid_until else None,
            "award_unit_price": str(rfq.award_unit_price),
            "reference": f"RFQ {rfq.rfq_no}",
        },
        "rfq": _serialize_rfq(db, rfq),
    }


def _serialize_rfq(db: Session, rfq: PpfRfq, reused: bool = False) -> Dict[str, Any]:
    quotes = (
        db.query(PpfQuote)
        .filter(PpfQuote.rfq_id == rfq.id)
        .order_by(PpfQuote.id)
        .all()
    )
    awarded = None
    if rfq.awarded_quote_id:
        awarded = next((q for q in quotes if q.id == rfq.awarded_quote_id), None)
    valid_until = rfq.quote_valid_until or (awarded.valid_until if awarded else None)
    expired = bool(valid_until and valid_until < date.today())
    return {
        "id": rfq.id,
        "rfq_no": rfq.rfq_no,
        "status": rfq.status,
        "material_code": rfq.material_code,
        "material_name": rfq.material_name,
        "specification": rfq.specification,
        "quantity": str(rfq.quantity) if rfq.quantity is not None else None,
        "award_unit_price": str(rfq.award_unit_price)
        if rfq.award_unit_price is not None
        else None,
        "cost_line_key": rfq.cost_line_key,
        "presale_ticket_id": rfq.presale_ticket_id,
        "presale_solution_id": rfq.presale_solution_id,
        "source_type": rfq.source_type,
        "quote_valid_until": valid_until.isoformat() if valid_until else None,
        "expired": expired,
        "valid_quote_count": sum(1 for q in quotes if q.is_valid),
        "awarded_supplier": awarded.supplier_name if awarded else None,
        "quoted_at": awarded.quoted_at.isoformat()
        if awarded and awarded.quoted_at
        else None,
        "reused": reused,
        "price_status": PENDING_LABEL
        if rfq.status not in ("AWARDED",)
        else ("已过期" if expired else "已定标"),
    }
