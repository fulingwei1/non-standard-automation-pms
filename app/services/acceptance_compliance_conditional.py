# -*- coding: utf-8 -*-
"""带条件验收尾款/质保金释放绑定逻辑。"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.acceptance_compliance import (
    ConditionalAcceptanceItem,
    ConditionalAcceptanceRelease,
)
from app.models.user import User
from app.services.acceptance_compliance_helpers import (
    CLOSED_STATUSES,
    RELEASE_UNLOCK_STATUSES,
    require_tenant_id,
    write_audit_log,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def count_open_blocking(items: Sequence[ConditionalAcceptanceItem]) -> int:
    return sum(
        1
        for item in items
        if item.is_blocking and item.status not in CLOSED_STATUSES
    )


def create_conditional_release(
    db: Session,
    user: User,
    *,
    acceptance_order_id: int,
    acceptance_mode: str = "CONDITIONAL",
    withheld_amount: Decimal = Decimal("0.00"),
    withheld_ratio: Optional[Decimal] = None,
    planned_release_date: Optional[date] = None,
    project_id: Optional[int] = None,
    items: Optional[List[Dict[str, Any]]] = None,
) -> ConditionalAcceptanceRelease:
    tenant_id = require_tenant_id(user)
    mode = (acceptance_mode or "CONDITIONAL").upper()
    if mode not in {"UNCONDITIONAL", "CONDITIONAL"}:
        raise HTTPException(
            status_code=400,
            detail="acceptance_mode 仅支持 UNCONDITIONAL 或 CONDITIONAL",
        )
    existing = (
        db.query(ConditionalAcceptanceRelease)
        .filter_by(tenant_id=tenant_id, acceptance_order_id=acceptance_order_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="该验收单已存在尾款管控记录")

    release = ConditionalAcceptanceRelease(
        tenant_id=tenant_id,
        acceptance_order_id=acceptance_order_id,
        project_id=project_id,
        acceptance_mode=mode,
        withheld_amount=withheld_amount or Decimal("0.00"),
        withheld_ratio=withheld_ratio,
        planned_release_date=planned_release_date,
        release_status="WITHHELD" if mode == "CONDITIONAL" else "READY_FOR_RELEASE",
        created_by=user.id,
    )
    db.add(release)
    db.flush()
    for raw in items or []:
        db.add(
            ConditionalAcceptanceItem(
                tenant_id=tenant_id,
                release_id=release.id,
                title=raw["title"],
                description=raw.get("description"),
                owner_user_id=raw.get("owner_user_id"),
                owner_name=raw.get("owner_name"),
                due_date=raw.get("due_date"),
                is_blocking=raw.get("is_blocking", True),
                status=(raw.get("status") or "OPEN").upper(),
            )
        )
    write_audit_log(
        db,
        tenant_id=tenant_id,
        event_type="CONDITIONAL_RELEASE_CREATED",
        message=f"登记{mode}终验尾款管控",
        severity="INFO",
        actor_id=user.id,
        acceptance_order_id=acceptance_order_id,
        release_id=release.id,
        detail={"withheld_amount": str(withheld_amount), "mode": mode},
    )
    db.commit()
    return get_conditional_release(db, user, release.id)


def get_conditional_release(
    db: Session, user: User, release_id: int
) -> ConditionalAcceptanceRelease:
    tenant_id = require_tenant_id(user)
    row = (
        db.query(ConditionalAcceptanceRelease)
        .options(joinedload(ConditionalAcceptanceRelease.items))
        .filter_by(id=release_id, tenant_id=tenant_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="尾款管控记录不存在")
    return row


def list_conditional_releases(
    db: Session,
    user: User,
    pagination: PaginationParams,
    keyword: Optional[str] = None,
    release_status: Optional[str] = None,
) -> Dict[str, Any]:
    tenant_id = require_tenant_id(user)
    query = (
        db.query(ConditionalAcceptanceRelease)
        .options(joinedload(ConditionalAcceptanceRelease.items))
        .filter_by(tenant_id=tenant_id)
    )
    if release_status:
        query = query.filter(
            ConditionalAcceptanceRelease.release_status == release_status
        )
    query = apply_keyword_filter(
        query,
        ConditionalAcceptanceRelease,
        keyword,
        ["acceptance_mode", "release_status", "unlock_note"],
    )
    total = query.count()
    query = query.order_by(ConditionalAcceptanceRelease.id.desc())
    items = apply_pagination(query, pagination.offset, pagination.limit).all()
    return pagination.to_response(items, total)


def try_auto_unlock(
    db: Session, user: User, release: ConditionalAcceptanceRelease
) -> None:
    if release.acceptance_mode != "CONDITIONAL":
        return
    if release.release_status in {"READY_FOR_RELEASE", "RELEASED"}:
        return
    if count_open_blocking(release.items or []) > 0:
        return
    release.release_status = "READY_FOR_RELEASE"
    release.unlocked_at = _utcnow()
    release.unlock_note = (
        release.unlock_note or "全部阻塞遗留项已闭环，系统自动解锁尾款/质保金"
    )
    write_audit_log(
        db,
        tenant_id=release.tenant_id,
        event_type="AUTO_UNLOCK_RELEASE",
        message="可催收尾款/释放质保金：遗留项已全部闭环",
        severity="INFO",
        actor_id=user.id,
        acceptance_order_id=release.acceptance_order_id,
        release_id=release.id,
        detail={"withheld_amount": str(release.withheld_amount)},
    )
    logger.info(
        "[ACCEPTANCE_TODO] tenant=%s release=%s order=%s amount=%s 可催收尾款/释放质保金",
        release.tenant_id,
        release.id,
        release.acceptance_order_id,
        release.withheld_amount,
    )


def update_item_status(
    db: Session,
    user: User,
    item_id: int,
    *,
    status_value: Optional[str] = None,
    **fields: Any,
) -> ConditionalAcceptanceItem:
    tenant_id = require_tenant_id(user)
    item = (
        db.query(ConditionalAcceptanceItem)
        .filter_by(id=item_id, tenant_id=tenant_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="遗留整改项不存在")
    if status_value:
        item.status = status_value.upper()
        if item.status in CLOSED_STATUSES:
            item.closed_at = _utcnow()
    for key in (
        "title",
        "description",
        "owner_user_id",
        "owner_name",
        "due_date",
        "is_blocking",
        "customer_confirm_sha256",
        "customer_confirm_filename",
    ):
        if key in fields and fields[key] is not None:
            setattr(item, key, fields[key])
    db.flush()
    release = get_conditional_release(db, user, item.release_id)
    try_auto_unlock(db, user, release)
    db.commit()
    db.refresh(item)
    return item


def update_release_status(
    db: Session,
    user: User,
    release_id: int,
    release_status: str,
    unlock_note: Optional[str] = None,
) -> ConditionalAcceptanceRelease:
    tenant_id = require_tenant_id(user)
    release = get_conditional_release(db, user, release_id)
    new_status = release_status.upper()
    if new_status in RELEASE_UNLOCK_STATUSES:
        open_blocking = count_open_blocking(release.items or [])
        if open_blocking > 0:
            write_audit_log(
                db,
                tenant_id=tenant_id,
                event_type="RELEASE_BLOCKED_OPEN_ITEMS",
                message=f"仍有 {open_blocking} 项未闭环阻塞遗留项，禁止释放尾款",
                severity="CRITICAL",
                actor_id=user.id,
                acceptance_order_id=release.acceptance_order_id,
                release_id=release.id,
                detail={"open_blocking": open_blocking, "attempted": new_status},
            )
            db.commit()
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "OPEN_BLOCKING_ITEMS",
                    "message": "仍有未闭环的阻塞型遗留项，禁止变更尾款/质保金为可释放或已释放",
                    "open_blocking_count": open_blocking,
                },
            )
    release.release_status = new_status
    if unlock_note:
        release.unlock_note = unlock_note
    if new_status in RELEASE_UNLOCK_STATUSES:
        release.unlocked_at = release.unlocked_at or _utcnow()
    write_audit_log(
        db,
        tenant_id=tenant_id,
        event_type="RELEASE_STATUS_UPDATED",
        message=f"尾款状态变更为 {new_status}",
        severity="INFO",
        actor_id=user.id,
        acceptance_order_id=release.acceptance_order_id,
        release_id=release.id,
        detail={"release_status": new_status},
    )
    db.commit()
    return get_conditional_release(db, user, release_id)


def release_to_response(release: ConditionalAcceptanceRelease) -> Dict[str, Any]:
    items = list(release.items or [])
    return {
        "id": release.id,
        "tenant_id": release.tenant_id,
        "acceptance_order_id": release.acceptance_order_id,
        "project_id": release.project_id,
        "acceptance_mode": release.acceptance_mode,
        "withheld_amount": release.withheld_amount,
        "withheld_ratio": release.withheld_ratio,
        "planned_release_date": release.planned_release_date,
        "release_status": release.release_status,
        "unlock_note": release.unlock_note,
        "unlocked_at": release.unlocked_at,
        "items": items,
        "open_blocking_count": count_open_blocking(items),
        "created_at": release.created_at,
        "updated_at": release.updated_at,
    }
