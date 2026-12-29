# -*- coding: utf-8 -*-
"""外协闭环查询辅助：租户隔离与通用取值。"""

from typing import Any, Optional, Type

from fastapi import HTTPException, status
from sqlalchemy.orm import Query, Session

from app.models.outsourcing import OutsourcingOrder
from app.models.user import User


def apply_tenant(query: Query, model: Type[Any], user: User) -> Query:
    """显式按用户租户过滤；框架 tenant_scope 仍会叠加。"""
    if getattr(user, "tenant_id", None) is not None:
        return query.filter(model.tenant_id == user.tenant_id)
    return query


def load_order(db: Session, order_id: int, user: User) -> OutsourcingOrder:
    """加载外协订单并校验租户。"""
    query = db.query(OutsourcingOrder).filter(OutsourcingOrder.id == order_id)
    if getattr(user, "tenant_id", None) is not None:
        query = query.filter(OutsourcingOrder.tenant_id == user.tenant_id)
    order = query.first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="外协订单不存在")
    return order


def assert_project_match(order: OutsourcingOrder, project_id: int) -> None:
    """校验项目归属，防止串料。"""
    if order.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="项目与外协订单不一致，禁止串料",
        )


def tenant_id_of(user: User) -> Optional[int]:
    """写操作使用的租户 ID。"""
    return getattr(user, "tenant_id", None)
