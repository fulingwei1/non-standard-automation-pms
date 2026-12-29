# -*- coding: utf-8 -*-
"""供应商绩效模块通用辅助。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Query, Session

from app.common.date_range import get_month_range_by_ym
from app.models.user import User
from app.models.vendor import Vendor
from app.services.supplier_performance.defaults import PERIOD_TYPES


def require_tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(status_code=403, detail="请选择有效公司")
    return int(user.tenant_id)


def tenant_filter(query: Query, model: Any, tenant_id: Optional[int]) -> Query:
    if tenant_id is not None and hasattr(model, "tenant_id"):
        return query.filter(model.tenant_id == tenant_id)
    return query


def money(value: Any) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(Decimal("0.01"))


def parse_period(period_type: str, period_key: str) -> tuple[date, date]:
    """解析 MONTH(YYYY-MM) / YEAR(YYYY) 为起止日期。"""
    ptype = (period_type or "MONTH").upper()
    if ptype not in PERIOD_TYPES:
        raise HTTPException(status_code=400, detail="period_type 仅支持 MONTH/YEAR")

    key = (period_key or "").strip()
    try:
        if ptype == "YEAR":
            year = int(key)
            return date(year, 1, 1), date(year, 12, 31)
        year_s, month_s = key.split("-", 1)
        return get_month_range_by_ym(int(year_s), int(month_s))
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"无效期间: {period_type}/{period_key}"
        ) from exc


def get_vendor_or_404(db: Session, vendor_id: int, tenant_id: int) -> Vendor:
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.tenant_id == tenant_id)
        .first()
    )
    if not vendor:
        # 兼容历史数据 tenant_id 为空
        vendor = (
            db.query(Vendor)
            .filter(Vendor.id == vendor_id)
            .filter((Vendor.tenant_id == tenant_id) | (Vendor.tenant_id.is_(None)))
            .first()
        )
    if not vendor:
        raise HTTPException(status_code=404, detail="供应商不存在")
    return vendor


def utcnow() -> datetime:
    return datetime.now()


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    return float(value)
