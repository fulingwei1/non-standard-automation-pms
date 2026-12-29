# -*- coding: utf-8 -*-
"""发出商品审计 API 公共依赖。"""

from __future__ import annotations

from fastapi import Depends, HTTPException

from app.api import deps
from app.core import security
from app.models.user import User

Database = Depends(deps.get_db)
ReadUser = Depends(security.require_permission("shipped_goods_audit:read"))
WriteUser = Depends(security.require_permission("shipped_goods_audit:write"))
ApproveUser = Depends(security.require_permission("shipped_goods_audit:approve"))


def tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(400, "当前用户缺少租户上下文")
    return user.tenant_id


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
