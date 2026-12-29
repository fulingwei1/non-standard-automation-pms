# -*- coding: utf-8 -*-
"""合格供应商名录（AVL）状态管理与核准入册。"""

from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.supplier_onboarding import SupplierAvlEntry
from app.models.vendor import Vendor
from app.services.supplier_onboarding.application_service import get_application
from app.services.supplier_onboarding.audit import write_audit_log
from app.services.supplier_onboarding.constants import (
    AVL_STATUSES,
    DEFAULT_AVL_VALID_DAYS,
    DEFAULT_NEXT_REVIEW_DAYS,
    SupplierOnboardingError,
)
from app.services.supplier_onboarding.sample_review_service import get_sample_review


def generate_avl_no(db: Session, tenant_id: int) -> str:
    """生成准入编号：AVL + yymmdd + 序号。"""
    today = date.today().strftime("%y%m%d")
    prefix = f"AVL{today}"
    count = (
        db.query(SupplierAvlEntry)
        .filter(
            SupplierAvlEntry.tenant_id == tenant_id,
            SupplierAvlEntry.avl_no.like(f"{prefix}%"),
        )
        .count()
    )
    return f"{prefix}{count + 1:03d}"


def _ensure_vendor(db: Session, tenant_id: int, vendor_id: int) -> Vendor:
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.tenant_id == tenant_id)
        .first()
    )
    if not vendor:
        # 兼容历史数据 tenant_id 为空的供应商主数据
        vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise SupplierOnboardingError("供应商不存在", "VENDOR_NOT_FOUND")
    return vendor


def approve_to_avl(
    db: Session,
    *,
    tenant_id: int,
    application_id: int,
    sample_review_id: int,
    actor_id: Optional[int],
    vendor_id: Optional[int] = None,
    status: str = "APPROVED",
    effective_days: int = DEFAULT_AVL_VALID_DAYS,
) -> SupplierAvlEntry:
    """三方通过后由审批人核准进入 AVL。"""
    if status not in {"APPROVED", "PROBATION"}:
        raise SupplierOnboardingError("入册初始状态仅支持 APPROVED/PROBATION", "INVALID_STATUS")

    app = get_application(db, tenant_id, application_id)
    review = get_sample_review(db, tenant_id, sample_review_id)
    if review.application_id != app.id:
        raise SupplierOnboardingError("打样评审与申请单不匹配", "REVIEW_MISMATCH")
    if review.status != "PASSED":
        raise SupplierOnboardingError(
            "三方会签未全部通过，禁止进入 AVL", "SAMPLE_GATE_BLOCKED"
        )
    if app.status not in {"PENDING_AVL", "IN_SAMPLE"}:
        raise SupplierOnboardingError(
            f"申请状态 {app.status} 不可核准入册", "INVALID_STATUS"
        )

    resolved_vendor_id = vendor_id or app.vendor_id
    if not resolved_vendor_id:
        raise SupplierOnboardingError("请指定关联供应商后再入册", "VENDOR_REQUIRED")
    _ensure_vendor(db, tenant_id, resolved_vendor_id)

    existing = (
        db.query(SupplierAvlEntry)
        .filter(
            SupplierAvlEntry.tenant_id == tenant_id,
            SupplierAvlEntry.vendor_id == resolved_vendor_id,
        )
        .first()
    )
    today = date.today()
    effective_to = today + timedelta(days=effective_days)
    next_review = today + timedelta(days=DEFAULT_NEXT_REVIEW_DAYS)

    if existing:
        entry = existing
        entry.application_id = app.id
        entry.sample_review_id = review.id
        entry.status = status
        entry.effective_from = today
        entry.effective_to = effective_to
        entry.next_review_date = next_review
        entry.approved_by = actor_id
        entry.approved_at = datetime.now()
        entry.status_reason = "重新核准入册"
        action = "AVL_REAPPROVE"
    else:
        entry = SupplierAvlEntry(
            tenant_id=tenant_id,
            vendor_id=resolved_vendor_id,
            application_id=app.id,
            sample_review_id=review.id,
            avl_no=generate_avl_no(db, tenant_id),
            status=status,
            effective_from=today,
            effective_to=effective_to,
            next_review_date=next_review,
            approved_by=actor_id,
            approved_at=datetime.now(),
        )
        db.add(entry)
        action = "AVL_APPROVE"

    app.vendor_id = resolved_vendor_id
    app.status = "APPROVED"
    db.flush()
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="avl",
        entity_id=entry.id,
        action=action,
        actor_id=actor_id,
        detail={
            "application_id": app.id,
            "vendor_id": resolved_vendor_id,
            "status": status,
            "avl_no": entry.avl_no,
        },
    )
    db.commit()
    db.refresh(entry)
    return entry


def update_avl_status(
    db: Session,
    *,
    tenant_id: int,
    avl_id: int,
    new_status: str,
    actor_id: Optional[int],
    reason: Optional[str] = None,
) -> SupplierAvlEntry:
    """AVL 状态流转（冻结/黑名单/复审过期等）。"""
    if new_status not in AVL_STATUSES:
        raise SupplierOnboardingError("无效 AVL 状态", "INVALID_AVL_STATUS")
    entry = (
        db.query(SupplierAvlEntry)
        .filter(SupplierAvlEntry.tenant_id == tenant_id, SupplierAvlEntry.id == avl_id)
        .first()
    )
    if not entry:
        raise SupplierOnboardingError("AVL 记录不存在", "AVL_NOT_FOUND")
    old = entry.status
    entry.status = new_status
    entry.status_reason = reason
    if new_status == "EXPIRED":
        entry.effective_to = date.today()
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="avl",
        entity_id=entry.id,
        action="STATUS_CHANGE",
        actor_id=actor_id,
        detail={"from": old, "to": new_status, "reason": reason},
    )
    db.commit()
    db.refresh(entry)
    return entry


def list_avl_entries(
    db: Session,
    *,
    tenant_id: int,
    status: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    query = db.query(SupplierAvlEntry).filter(SupplierAvlEntry.tenant_id == tenant_id)
    if status:
        query = query.filter(SupplierAvlEntry.status == status)
    total = query.count()
    items = query.order_by(SupplierAvlEntry.id.desc()).offset(offset).limit(limit).all()
    return {"items": items, "total": total}


def get_avl_by_vendor(
    db: Session, tenant_id: int, vendor_id: int
) -> Optional[SupplierAvlEntry]:
    return (
        db.query(SupplierAvlEntry)
        .filter(
            SupplierAvlEntry.tenant_id == tenant_id,
            SupplierAvlEntry.vendor_id == vendor_id,
        )
        .first()
    )
