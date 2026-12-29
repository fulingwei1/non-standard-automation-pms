# -*- coding: utf-8 -*-
"""租户隔离与订单加载。"""

from typing import Any, Optional, Type

from fastapi import HTTPException, status
from sqlalchemy.orm import Query, Session

from app.models.outsourcing import OutsourcingOrder
from app.models.user import User


def apply_tenant(query: Query, model: Type[Any], user: User) -> Query:
    if getattr(user, "tenant_id", None) is not None:
        return query.filter(model.tenant_id == user.tenant_id)
    return query


def tenant_id_of(user: User) -> Optional[int]:
    return getattr(user, "tenant_id", None)


def load_order(db: Session, order_id: int, user: User) -> OutsourcingOrder:
    query = db.query(OutsourcingOrder).filter(OutsourcingOrder.id == order_id)
    if getattr(user, "tenant_id", None) is not None:
        query = query.filter(OutsourcingOrder.tenant_id == user.tenant_id)
    order = query.first()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="外协订单不存在"
        )
    return order


def require_tenant(user: User) -> Optional[int]:
    """返回租户 ID；无租户时允许 None（单租户开发库）。"""
    return tenant_id_of(user)
