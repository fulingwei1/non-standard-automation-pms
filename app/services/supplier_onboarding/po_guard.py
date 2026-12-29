# -*- coding: utf-8 -*-
"""采购下单前置硬拦截：未入 AVL / 冻结 / 黑名单 / 资质过期。"""

from datetime import date
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.supplier_onboarding import (
    SupplierAvlEntry,
    SupplierOnboardingApplication,
    SupplierQualificationDoc,
)
from app.models.vendor import Vendor
from app.services.supplier_onboarding.constants import (
    AVL_ORDER_ALLOWED,
    ERR_AVL_BLACKLISTED,
    ERR_AVL_EXPIRED,
    ERR_AVL_PENDING,
    ERR_AVL_SUSPENDED,
    ERR_MISSING_VENDOR,
    ERR_NOT_IN_AVL,
    ERR_QUAL_EXPIRED,
    REQUIRED_DOC_LABELS,
    REQUIRED_DOC_TYPES,
    SupplierOnboardingError,
)


def is_avl_enforcement_active(db: Session, tenant_id: int) -> bool:
    """租户已启用准入/AVL 模块时开启全面硬拦截。"""
    has_avl = (
        db.query(SupplierAvlEntry.id)
        .filter(SupplierAvlEntry.tenant_id == tenant_id)
        .limit(1)
        .first()
        is not None
    )
    if has_avl:
        return True
    return (
        db.query(SupplierOnboardingApplication.id)
        .filter(SupplierOnboardingApplication.tenant_id == tenant_id)
        .limit(1)
        .first()
        is not None
    )


def _block(message: str, error_code: str) -> Dict[str, Any]:
    return {
        "allowed": False,
        "error_code": error_code,
        "message": message,
    }


def _ok(avl: SupplierAvlEntry) -> Dict[str, Any]:
    return {
        "allowed": True,
        "error_code": None,
        "message": "供应商允许下单",
        "avl_no": avl.avl_no,
        "avl_status": avl.status,
    }


def _check_expired_quals(
    db: Session, tenant_id: int, application_id: Optional[int], today: date
) -> Optional[Dict[str, Any]]:
    if not application_id:
        return None
    docs = (
        db.query(SupplierQualificationDoc)
        .filter(
            SupplierQualificationDoc.tenant_id == tenant_id,
            SupplierQualificationDoc.application_id == application_id,
            SupplierQualificationDoc.doc_type.in_(REQUIRED_DOC_TYPES),
        )
        .all()
    )
    for doc in docs:
        if doc.expiry_date and doc.expiry_date < today:
            label = REQUIRED_DOC_LABELS.get(doc.doc_type, doc.doc_type)
            return _block(
                f"核心资质已过期：{label}（有效期至 {doc.expiry_date.isoformat()}）",
                ERR_QUAL_EXPIRED,
            )
    return None


def check_supplier_po_allowed(
    db: Session,
    *,
    tenant_id: int,
    vendor_id: Optional[int],
    today: Optional[date] = None,
    enforce_if_inactive: bool = True,
) -> Dict[str, Any]:
    """
    采购下单前置硬拦截校验。

    返回 dict：allowed / error_code / message；允许时附带 avl_no。
    enforce_if_inactive=False 时：租户尚未启用准入模块则放行（兼容存量采购）。
    """
    today = today or date.today()
    if not vendor_id:
        return _block("供应商ID缺失", ERR_MISSING_VENDOR)

    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        return _block("供应商不存在", ERR_MISSING_VENDOR)

    avl = (
        db.query(SupplierAvlEntry)
        .filter(
            SupplierAvlEntry.tenant_id == tenant_id,
            SupplierAvlEntry.vendor_id == vendor_id,
        )
        .first()
    )

    if avl is None:
        if not enforce_if_inactive and not is_avl_enforcement_active(db, tenant_id):
            return {
                "allowed": True,
                "error_code": None,
                "message": "租户未启用 AVL 硬拦截，兼容放行",
                "avl_no": None,
                "avl_status": None,
            }
        return _block("供应商未进入合格供应商名录（AVL），禁止下单", ERR_NOT_IN_AVL)

    if avl.status == "PENDING":
        return _block("供应商 AVL 状态为待核准，禁止下单", ERR_AVL_PENDING)
    if avl.status == "SUSPENDED":
        return _block("供应商已冻结，禁止下单", ERR_AVL_SUSPENDED)
    if avl.status == "BLACKLISTED":
        return _block("供应商已列入黑名单，禁止下单", ERR_AVL_BLACKLISTED)
    if avl.status == "EXPIRED":
        return _block("供应商 AVL 已过期，禁止下单", ERR_AVL_EXPIRED)

    if avl.effective_to and avl.effective_to < today:
        return _block(
            f"供应商 AVL 有效期已截止（{avl.effective_to.isoformat()}）",
            ERR_AVL_EXPIRED,
        )

    if avl.status not in AVL_ORDER_ALLOWED:
        return _block(
            f"供应商 AVL 状态 {avl.status} 不允许下单",
            ERR_NOT_IN_AVL,
        )

    qual_block = _check_expired_quals(db, tenant_id, avl.application_id, today)
    if qual_block:
        return qual_block
    return _ok(avl)


def assert_supplier_po_allowed(
    db: Session,
    *,
    tenant_id: int,
    vendor_id: Optional[int],
    enforce_if_inactive: bool = False,
) -> Dict[str, Any]:
    """硬拦截：不允许时抛出 SupplierOnboardingError。

    采购下单入口默认 enforce_if_inactive=False（模块未启用时兼容放行）；
    校验 API / 单测可传 True 做严格校验。
    """
    result = check_supplier_po_allowed(
        db,
        tenant_id=tenant_id,
        vendor_id=vendor_id,
        enforce_if_inactive=enforce_if_inactive,
    )
    if not result["allowed"]:
        raise SupplierOnboardingError(result["message"], result["error_code"])
    return result
