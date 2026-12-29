# -*- coding: utf-8 -*-
"""租户与权限辅助。"""

from fastapi import HTTPException
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models.user import User


def require_tenant(user: User) -> int:
    if not user or not user.is_active:
        raise HTTPException(403, "需要有效登录账号")
    if not user.tenant_id:
        raise HTTPException(403, "需要绑定租户后才能操作质检隔离联动")
    return int(user.tenant_id)


def has_table(db: Session, model) -> bool:
    return inspect(db.connection()).has_table(model.__tablename__)


def next_seq(db: Session, model, tenant_id: int) -> int:
    total = db.query(model).filter_by(tenant_id=tenant_id).count()
    return total + 1
