# -*- coding: utf-8 -*-
"""采购主入口内控门禁：AVL、三方比价/价格公允、关联方交易。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import PpfConfig, PpfRfq
from app.models.related_party_control import RelatedParty
from app.models.vendor import Vendor
from app.services.procurement_price_fairness import engine as ppf_engine
from app.services.procurement_price_fairness.defaults import (
    DEFAULT_COMPARISON_THRESHOLD,
    DEFAULT_DEVIATION_RATIO,
    DEFAULT_MIN_QUOTE_COUNT,
)
from app.services.supplier_onboarding.constants import SupplierOnboardingError
from app.services.supplier_onboarding.po_guard import assert_supplier_po_allowed


_REASON_MESSAGES = {
    "single_source_reason_required": (
        "采购金额达到三方比价门槛，但有效报价不足；"
        "请补充比价报价，或填写单一来源理由并完成特批"
    ),
    "single_source_approval_required": (
        "单一来源采购尚未完成特批审批，禁止下单/提交"
    ),
    "premium_reason_required": (
        "定标价格偏离历史均价红线或非最低价中标，请填写溢价说明并完成特批"
    ),
    "premium_approval_required": (
        "溢价/非最低价中标尚未完成特批审批，禁止下单/提交"
    ),
}


def assert_purchase_supplier_avl(
    db: Session,
    *,
    tenant_id: Optional[int],
    vendor_id: Optional[int],
) -> Dict[str, Any]:
    """AVL 硬拦截；租户未启用准入模块时兼容放行。"""
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过 AVL 校验"}
    try:
        return assert_supplier_po_allowed(
            db, tenant_id=int(tenant_id), vendor_id=vendor_id
        )
    except SupplierOnboardingError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": exc.message, "error_code": exc.error_code},
        ) from exc


def is_price_fairness_enforcement_active(db: Session, tenant_id: Optional[int]) -> bool:
    """租户已产生询比价台账，或显式启用了比价配置时开启主入口门禁。"""
    if tenant_id is None:
        return False
    has_rfq = (
        db.query(PpfRfq.id)
        .filter(PpfRfq.tenant_id == tenant_id)
        .limit(1)
        .first()
        is not None
    )
    if has_rfq:
        return True
    cfg = (
        db.query(PpfConfig)
        .filter(PpfConfig.tenant_id == tenant_id, PpfConfig.is_active.is_(True))
        .first()
    )
    # 仅当配置已存在且租户主动维护过（有更新人）时视为启用，避免 get_or_create 误开
    return bool(cfg and cfg.updated_by is not None)


def _load_ppf_thresholds(
    db: Session, tenant_id: Optional[int]
) -> tuple[Decimal, int, Decimal, bool]:
    cfg = None
    if tenant_id is not None:
        cfg = (
            db.query(PpfConfig)
            .filter(PpfConfig.tenant_id == tenant_id)
            .first()
        )
    if not cfg:
        return (
            DEFAULT_COMPARISON_THRESHOLD,
            DEFAULT_MIN_QUOTE_COUNT,
            DEFAULT_DEVIATION_RATIO,
            True,
        )
    return (
        Decimal(str(cfg.comparison_threshold_amount or DEFAULT_COMPARISON_THRESHOLD)),
        int(cfg.min_quote_count or DEFAULT_MIN_QUOTE_COUNT),
        Decimal(str(cfg.deviation_ratio_threshold or DEFAULT_DEVIATION_RATIO)),
        bool(cfg.require_premium_on_non_lowest),
    )


def assert_purchase_price_fairness(
    db: Session,
    *,
    tenant_id: Optional[int],
    estimated_amount: Any,
    quotes: Optional[Sequence[Any]] = None,
    award_unit_price: Optional[Any] = None,
    historical_avg_price: Optional[Any] = None,
    is_single_source: bool = False,
    single_source_reason: Optional[str] = None,
    single_source_approved: bool = False,
    premium_reason: Optional[str] = None,
    premium_approved: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    """三方比价与价格公允门禁。

    默认仅在租户已启用比价模块，或调用方 force=True / 显式传入 quotes 时拦截。
    """
    quotes = list(quotes or [])
    enforce = force or bool(quotes) or is_price_fairness_enforcement_active(
        db, tenant_id
    )
    if not enforce:
        return {
            "allowed": True,
            "message": "租户未启用采购比价公允门禁，兼容放行",
        }

    threshold, min_count, deviation, require_premium = _load_ppf_thresholds(
        db, tenant_id
    )
    gate = ppf_engine.check_comparison_gate(
        estimated_amount=estimated_amount,
        quotes=quotes,
        threshold=threshold,
        min_quote_count=min_count,
        is_single_source=is_single_source,
        single_source_reason=single_source_reason,
        single_source_approved=single_source_approved,
    )
    if not gate.get("allowed"):
        reason = gate.get("reason") or "comparison_gate_blocked"
        raise HTTPException(
            status_code=400,
            detail={
                "message": _REASON_MESSAGES.get(
                    reason, f"三方比价门禁未通过：{reason}"
                ),
                "error_code": "PRICE_COMPARISON_GATE",
                "gate": gate,
            },
        )

    if award_unit_price is not None and (
        historical_avg_price is not None or quotes
    ):
        fairness = ppf_engine.check_price_fairness(
            award_unit_price=award_unit_price,
            historical_avg_price=historical_avg_price or 0,
            quotes=quotes,
            deviation_threshold=deviation,
            require_premium_on_non_lowest=require_premium,
            premium_reason=premium_reason,
            premium_approved=premium_approved,
        )
        if not fairness.get("allowed"):
            reason = fairness.get("reason") or "price_fairness_blocked"
            raise HTTPException(
                status_code=400,
                detail={
                    "message": _REASON_MESSAGES.get(
                        reason, f"价格公允性门禁未通过：{reason}"
                    ),
                    "error_code": "PRICE_FAIRNESS_GATE",
                    "fairness": fairness,
                },
            )
        return {"allowed": True, "gate": gate, "fairness": fairness}
    return {"allowed": True, "gate": gate}


def find_related_party_for_vendor(
    db: Session,
    *,
    tenant_id: Optional[int],
    vendor_id: Optional[int],
) -> Optional[RelatedParty]:
    """按供应商映射 ID / 名称 / 执照号匹配关联方名录。"""
    if tenant_id is None or not vendor_id:
        return None
    by_map = (
        db.query(RelatedParty)
        .filter(
            RelatedParty.tenant_id == tenant_id,
            RelatedParty.status == "ACTIVE",
            RelatedParty.mapped_supplier_id == vendor_id,
        )
        .first()
    )
    if by_map:
        return by_map

    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        return None
    name = (vendor.supplier_name or "").strip()
    if name:
        by_name = (
            db.query(RelatedParty)
            .filter(
                RelatedParty.tenant_id == tenant_id,
                RelatedParty.status == "ACTIVE",
                RelatedParty.party_name == name,
            )
            .first()
        )
        if by_name:
            return by_name

    license_no = (getattr(vendor, "business_license", None) or "").strip()
    if license_no:
        by_uscc = (
            db.query(RelatedParty)
            .filter(
                RelatedParty.tenant_id == tenant_id,
                RelatedParty.status == "ACTIVE",
                RelatedParty.unified_social_credit_code == license_no,
            )
            .first()
        )
        if by_uscc:
            return by_uscc
    return None


def assert_purchase_order_related_party(
    db: Session,
    *,
    tenant_id: Optional[int],
    vendor_id: Optional[int],
    related_party_approved: bool = False,
    related_party_approval_level: Optional[str] = None,
    related_party_recusal_done: bool = False,
) -> Dict[str, Any]:
    """关联方交易检查：命中关联方时须完成分级审批与回避。"""
    party = find_related_party_for_vendor(
        db, tenant_id=tenant_id, vendor_id=vendor_id
    )
    if party is None:
        return {"allowed": True, "message": "未命中关联方名录", "related_party": None}

    if not related_party_approved:
        raise HTTPException(
            status_code=403,
            detail={
                "message": (
                    f"供应商「{party.party_name}」属于关联方"
                    f"（{party.relation_type}），采购须完成关联交易分级审批后方可下单"
                ),
                "error_code": "RELATED_PARTY_APPROVAL_REQUIRED",
                "related_party_id": party.id,
            },
        )
    if not related_party_recusal_done:
        raise HTTPException(
            status_code=403,
            detail={
                "message": (
                    f"关联方「{party.party_name}」交易须完成利益冲突回避确认"
                ),
                "error_code": "RELATED_PARTY_RECUSAL_REQUIRED",
                "related_party_id": party.id,
            },
        )
    return {
        "allowed": True,
        "related_party_id": party.id,
        "approval_level": related_party_approval_level,
        "message": "关联方交易审批与回避已确认",
    }


def assert_purchase_order_gates(
    db: Session,
    *,
    tenant_id: Optional[int],
    vendor_id: Optional[int],
    estimated_amount: Any = 0,
    payload: Optional[Dict[str, Any]] = None,
    award_unit_price: Optional[Any] = None,
) -> Dict[str, Any]:
    """采购创建/提交统一门禁入口。"""
    data = payload or {}
    avl = assert_purchase_supplier_avl(
        db, tenant_id=tenant_id, vendor_id=vendor_id
    )
    fairness = assert_purchase_price_fairness(
        db,
        tenant_id=tenant_id,
        estimated_amount=estimated_amount,
        quotes=data.get("comparison_quotes") or data.get("quotes") or [],
        award_unit_price=award_unit_price
        if award_unit_price is not None
        else data.get("award_unit_price"),
        historical_avg_price=data.get("historical_avg_price"),
        is_single_source=bool(data.get("is_single_source")),
        single_source_reason=data.get("single_source_reason"),
        single_source_approved=bool(
            data.get("single_source_approved")
            or str(data.get("single_source_approval_status") or "").upper()
            == "APPROVED"
        ),
        premium_reason=data.get("premium_reason"),
        premium_approved=bool(
            data.get("premium_approved")
            or str(data.get("premium_approval_status") or "").upper() == "APPROVED"
        ),
        force=bool(data.get("enforce_price_fairness")),
    )
    related = assert_purchase_order_related_party(
        db,
        tenant_id=tenant_id,
        vendor_id=vendor_id,
        related_party_approved=bool(data.get("related_party_approved")),
        related_party_approval_level=data.get("related_party_approval_level"),
        related_party_recusal_done=bool(data.get("related_party_recusal_done")),
    )
    return {"avl": avl, "fairness": fairness, "related_party": related}
