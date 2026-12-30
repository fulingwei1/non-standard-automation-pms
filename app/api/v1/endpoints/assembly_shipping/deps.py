# -*- coding: utf-8 -*-
"""装配发运闭环 API 依赖。"""

from fastapi import HTTPException, status

from app.models.user import User
from app.services.assembly_shipping import (
    AssemblyCommissioningService,
    ShipmentOrderService,
)
from sqlalchemy.orm import Session


def require_tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少租户上下文",
        )
    return int(user.tenant_id)


def assembly_service(db: Session, user: User) -> AssemblyCommissioningService:
    return AssemblyCommissioningService(db, require_tenant_id(user))


def shipment_service(db: Session, user: User) -> ShipmentOrderService:
    return ShipmentOrderService(db, require_tenant_id(user))
