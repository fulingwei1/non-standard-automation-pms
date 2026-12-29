# -*- coding: utf-8 -*-
"""采购比价公允性共用辅助方法。"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.procurement_price_fairness.defaults import MONEY_QUANT, PRICE_QUANT


def require_tenant_id(user: User) -> int:
    tenant_id = getattr(user, "tenant_id", None)
    if tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="请选择有效公司（缺少 tenant_id）",
        )
    return int(tenant_id)


def tenant_filter(query, model, tenant_id: Optional[int]):
    if tenant_id is not None and hasattr(model, "tenant_id"):
        return query.filter(model.tenant_id == tenant_id)
    return query


def to_decimal(value: Any, quant: Decimal = PRICE_QUANT) -> Decimal:
    try:
        if value is None or value == "":
            return Decimal("0").quantize(quant)
        return Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0").quantize(quant)


def money(value: Any) -> Decimal:
    return to_decimal(value, MONEY_QUANT)


def unit_price(value: Any) -> Decimal:
    return to_decimal(value, PRICE_QUANT)


def get_rfq_or_404(db: Session, rfq_id: int, tenant_id: Optional[int], model):
    query = db.query(model).filter(model.id == rfq_id)
    query = tenant_filter(query, model, tenant_id)
    row = query.first()
    if not row:
        raise HTTPException(status_code=404, detail="询比价单不存在")
    return row
