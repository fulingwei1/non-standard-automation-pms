# -*- coding: utf-8 -*-
"""催料跟进、承诺变更、替代料与导出。"""

from __future__ import annotations

from datetime import date
from typing import Any, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.long_lead_kit import (
    LongLeadAlternativePlan,
    LongLeadBottleneckItem,
    LongLeadExpediteLog,
    LongLeadPromiseHistory,
)
from app.models.material import Material
from app.models.user import User
from app.services.long_lead_kit.helpers import tenant_filter


def get_bottleneck(
    db: Session, item_id: int, tenant_id: Optional[int] = None
) -> LongLeadBottleneckItem:
    query = db.query(LongLeadBottleneckItem).filter(
        LongLeadBottleneckItem.id == item_id
    )
    query = tenant_filter(query, LongLeadBottleneckItem, tenant_id)
    item = query.first()
    if not item:
        raise HTTPException(status_code=404, detail="缺料项不存在")
    return item


def _user_display(user: Optional[User]) -> tuple[Optional[int], Optional[str]]:
    if not user:
        return None, None
    name = (
        getattr(user, "display_name", None)
        or getattr(user, "real_name", None)
        or getattr(user, "username", None)
    )
    return user.id, name


def add_expedite_log(
    db: Session,
    item_id: int,
    *,
    content: str,
    action_type: str = "FOLLOW_UP",
    promised_date: Optional[date] = None,
    contact_person: Optional[str] = None,
    channel: Optional[str] = None,
    user: Optional[User] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadExpediteLog:
    item = get_bottleneck(db, item_id, tenant_id)
    previous = item.promised_date
    user_id, user_name = _user_display(user)

    log = LongLeadExpediteLog(
        tenant_id=tenant_id,
        bottleneck_item_id=item.id,
        project_id=item.project_id,
        material_id=item.material_id,
        action_type=action_type,
        content=content,
        promised_date=promised_date,
        previous_promised_date=previous,
        contact_person=contact_person,
        channel=channel,
        created_by=user_id,
        created_by_name=user_name,
    )
    db.add(log)
    db.flush()

    if promised_date and promised_date != previous:
        slip = max(0, (promised_date - previous).days) if previous else 0
        db.add(
            LongLeadPromiseHistory(
                tenant_id=log.tenant_id,
                bottleneck_item_id=item.id,
                project_id=item.project_id,
                material_id=item.material_id,
                supplier_id=item.supplier_id,
                previous_date=previous,
                new_date=promised_date,
                slip_days=slip,
                reason=content,
                changed_by=user_id,
                expedite_log_id=log.id,
            )
        )
        item.promised_date = promised_date
        item.eta = promised_date
        log.action_type = "PROMISE_UPDATE"

    db.commit()
    db.refresh(log)
    return log


def list_expedite_logs(
    db: Session, item_id: int, tenant_id: Optional[int] = None
) -> List[LongLeadExpediteLog]:
    item = get_bottleneck(db, item_id, tenant_id)
    return (
        db.query(LongLeadExpediteLog)
        .filter(LongLeadExpediteLog.bottleneck_item_id == item.id)
        .order_by(LongLeadExpediteLog.id.desc())
        .all()
    )


def list_promise_histories(
    db: Session,
    *,
    item_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> List[LongLeadPromiseHistory]:
    query = db.query(LongLeadPromiseHistory)
    query = tenant_filter(query, LongLeadPromiseHistory, tenant_id)
    if item_id:
        query = query.filter(LongLeadPromiseHistory.bottleneck_item_id == item_id)
    if supplier_id:
        query = query.filter(LongLeadPromiseHistory.supplier_id == supplier_id)
    return query.order_by(LongLeadPromiseHistory.id.desc()).all()


def add_alternative_plan(
    db: Session,
    item_id: int,
    *,
    alternative_material_id: Optional[int] = None,
    alternative_material_code: Optional[str] = None,
    alternative_material_name: Optional[str] = None,
    alternative_supplier: Optional[str] = None,
    expected_arrival_date: Optional[date] = None,
    description: Optional[str] = None,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadAlternativePlan:
    item = get_bottleneck(db, item_id, tenant_id)
    if alternative_material_id:
        alt = db.query(Material).filter(Material.id == alternative_material_id).first()
        if alt:
            alternative_material_code = alternative_material_code or alt.material_code
            alternative_material_name = alternative_material_name or alt.material_name

    plan = LongLeadAlternativePlan(
        tenant_id=tenant_id,
        bottleneck_item_id=item.id,
        project_id=item.project_id,
        original_material_id=item.material_id,
        alternative_material_id=alternative_material_id,
        alternative_material_code=alternative_material_code,
        alternative_material_name=alternative_material_name,
        alternative_supplier=alternative_supplier,
        expected_arrival_date=expected_arrival_date,
        status="PROPOSED",
        description=description,
        created_by=user_id,
    )
    db.add(plan)
    parts = [
        alternative_material_code or "",
        alternative_material_name or "",
        alternative_supplier or "",
    ]
    item.alternative_plan = " / ".join([p for p in parts if p]) or description
    db.commit()
    db.refresh(plan)
    return plan


def list_bottleneck_items(
    db: Session,
    *,
    tenant_id: Optional[int] = None,
    traffic_light: Optional[str] = None,
    project_id: Optional[int] = None,
    buyer_id: Optional[int] = None,
    min_delay_days: Optional[int] = None,
    status_filter: str = "OPEN",
) -> List[LongLeadBottleneckItem]:
    query = db.query(LongLeadBottleneckItem)
    query = tenant_filter(query, LongLeadBottleneckItem, tenant_id)
    if status_filter:
        query = query.filter(LongLeadBottleneckItem.status == status_filter)
    if traffic_light:
        query = query.filter(
            LongLeadBottleneckItem.traffic_light == traffic_light.upper()
        )
    if project_id:
        query = query.filter(LongLeadBottleneckItem.project_id == project_id)
    if buyer_id:
        query = query.filter(LongLeadBottleneckItem.buyer_id == buyer_id)
    if min_delay_days is not None:
        query = query.filter(LongLeadBottleneckItem.delay_days >= min_delay_days)
    return query.order_by(
        LongLeadBottleneckItem.delay_days.desc(),
        LongLeadBottleneckItem.shortage_qty.desc(),
    ).all()


def export_expedite_rows(
    db: Session,
    *,
    tenant_id: Optional[int] = None,
    traffic_light: Optional[str] = None,
    project_id: Optional[int] = None,
    buyer_id: Optional[int] = None,
    min_delay_days: Optional[int] = None,
) -> Tuple[List[str], List[List[Any]]]:
    items = list_bottleneck_items(
        db,
        tenant_id=tenant_id,
        traffic_light=traffic_light,
        project_id=project_id,
        buyer_id=buyer_id,
        min_delay_days=min_delay_days,
    )
    headers = [
        "项目ID",
        "物料编码",
        "物料名称",
        "红绿灯",
        "缺口数量",
        "供应商",
        "预计到货日",
        "承诺到货日",
        "需用日",
        "延误天数",
        "装配节点",
        "采购单号",
        "跟单人",
        "替代方案",
    ]
    rows: List[List[Any]] = []
    for item in items:
        rows.append(
            [
                item.project_id,
                item.material_code,
                item.material_name,
                item.traffic_light,
                float(item.shortage_qty or 0),
                item.supplier_name or "",
                item.eta.isoformat() if item.eta else "",
                item.promised_date.isoformat() if item.promised_date else "",
                item.required_date.isoformat() if item.required_date else "",
                item.delay_days or 0,
                item.assembly_stage_code or "S5",
                item.purchase_order_no or "",
                item.buyer_name or "",
                item.alternative_plan or "",
            ]
        )
    return headers, rows
