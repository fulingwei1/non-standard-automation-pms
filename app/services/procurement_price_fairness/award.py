# -*- coding: utf-8 -*-
"""定标门禁与定标落库。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import PpfApproval, PpfRfq
from app.models.user import User
from app.services.procurement_price_fairness import engine
from app.services.procurement_price_fairness import history as history_mod
from app.services.procurement_price_fairness.helpers import money, unit_price


def evaluate_award_gate(
    db: Session,
    rfq: PpfRfq,
    *,
    quote_id: int,
    config,
    premium_reason: Optional[str] = None,
    tenant_id: Optional[int] = None,
) -> Dict[str, Any]:
    quotes = list(rfq.quotes)
    selected = next((q for q in quotes if q.id == quote_id), None)
    if not selected or not selected.is_valid:
        raise HTTPException(status_code=400, detail="定标报价无效或不存在")
    gate = engine.check_comparison_gate(
        estimated_amount=rfq.estimated_amount,
        quotes=quotes,
        threshold=config.comparison_threshold_amount,
        min_quote_count=config.min_quote_count,
        is_single_source=rfq.is_single_source,
        single_source_reason=rfq.single_source_reason,
        single_source_approved=rfq.single_source_approval_status == "APPROVED",
    )
    hist = history_mod.get_history_for_material(
        db,
        tenant_id=tenant_id,
        material_code=rfq.material_code,
        specification=rfq.specification,
    )
    hist_avg = hist.weighted_avg_price if hist else Decimal("0")
    fairness = engine.check_price_fairness(
        award_unit_price=selected.unit_price_untaxed,
        historical_avg_price=hist_avg,
        quotes=quotes,
        deviation_threshold=config.deviation_ratio_threshold,
        require_premium_on_non_lowest=config.require_premium_on_non_lowest,
        premium_reason=premium_reason or rfq.premium_reason,
        premium_approved=rfq.premium_approval_status == "APPROVED",
    )
    return {
        "comparison_gate": gate,
        "fairness": fairness,
        "selected_quote_id": selected.id,
        "selected_unit_price": str(unit_price(selected.unit_price_untaxed)),
        "historical_avg_price": str(unit_price(hist_avg)),
        "allowed": gate["allowed"] and fairness["allowed"],
    }


def award_rfq(
    db: Session,
    rfq: PpfRfq,
    *,
    quote_id: int,
    evaluation: Dict[str, Any],
    premium_reason: Optional[str],
    user: Optional[User],
    tenant_id: Optional[int],
    audit_fn,
    submit_premium_if_needed: bool = True,
) -> Dict[str, Any]:
    gate = evaluation["comparison_gate"]
    fairness = evaluation["fairness"]

    if not gate["allowed"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "三方比价门禁未通过，未获批禁止定标", "gate": gate},
        )

    if not fairness["allowed"]:
        if (
            submit_premium_if_needed
            and fairness["reason"] == "premium_approval_required"
            and (premium_reason or rfq.premium_reason)
        ):
            rfq.premium_reason = (premium_reason or rfq.premium_reason or "").strip()
            rfq.premium_approval_status = "PENDING"
            rfq.status = "PENDING_PREMIUM"
            rfq.deviation_ratio = engine.ratio(fairness["deviation_ratio"])
            rfq.is_lowest_award = fairness["is_lowest_award"]
            approval = PpfApproval(
                tenant_id=tenant_id,
                rfq_id=rfq.id,
                approval_type="PREMIUM_DEVIATION",
                status="PENDING",
                reason=rfq.premium_reason,
                requested_by=user.id if user else None,
                snapshot_json=json.dumps(evaluation, ensure_ascii=False, default=str),
            )
            db.add(approval)
            audit_fn(
                action="PREMIUM_SUBMITTED",
                rfq_id=rfq.id,
                actor_id=user.id if user else None,
                detail=evaluation,
                tenant_id=tenant_id,
            )
            db.commit()
            db.refresh(approval)
            return {
                "awarded": False,
                "pending_premium_approval": True,
                "approval_id": approval.id,
                "evaluation": evaluation,
            }
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "历史价偏离红线或非最低价中标，须填写溢价说明并完成升级审批",
                "fairness": fairness,
            },
        )

    selected = next(q for q in rfq.quotes if q.id == quote_id)
    rfq.awarded_quote_id = selected.id
    rfq.award_unit_price = unit_price(selected.unit_price_untaxed)
    rfq.award_amount = money(
        unit_price(selected.unit_price_untaxed) * unit_price(rfq.quantity)
    )
    rfq.deviation_ratio = engine.ratio(fairness["deviation_ratio"])
    rfq.is_lowest_award = fairness["is_lowest_award"]
    rfq.status = "AWARDED"
    rfq.awarded_by = user.id if user else None
    rfq.awarded_at = datetime.now(timezone.utc)
    # 定标后写入报价有效期，供售前核价 recheck_price 校验
    if getattr(selected, "valid_until", None):
        rfq.quote_valid_until = selected.valid_until
    elif getattr(selected, "quoted_at", None):
        rfq.quote_valid_until = selected.quoted_at + timedelta(days=90)
    else:
        rfq.quote_valid_until = date.today() + timedelta(days=90)
    audit_fn(
        action="RFQ_AWARDED",
        rfq_id=rfq.id,
        actor_id=user.id if user else None,
        detail=evaluation,
        tenant_id=tenant_id,
    )
    history_mod.rebuild_history_prices(db, tenant_id)
    db.commit()
    db.refresh(rfq)
    return {"awarded": True, "rfq_id": rfq.id, "evaluation": evaluation}
