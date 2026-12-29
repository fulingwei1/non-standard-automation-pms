# -*- coding: utf-8 -*-
"""金额与租户查询辅助。"""

from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

ZERO = Decimal("0.00")


def money(value: Any) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value)).quantize(Decimal("0.01"))


def rate(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def tenant_get(db: Session, model, tenant_id: int, obj_id: int):
    row = db.query(model).filter_by(id=obj_id, tenant_id=tenant_id).first()
    if not row:
        raise HTTPException(404, "记录不存在或无权访问")
    return row
