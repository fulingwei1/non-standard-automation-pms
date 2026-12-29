# -*- coding: utf-8 -*-
"""固定资产全生命周期 API 公共依赖。"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException

from app.api import deps
from app.core import security
from app.models.user import User

Database = Depends(deps.get_db)
ReadUser = Depends(security.require_permission("fixed_asset_lifecycle:read"))
WriteUser = Depends(security.require_permission("fixed_asset_lifecycle:write"))
ApproveUser = Depends(security.require_permission("fixed_asset_lifecycle:approve"))
ExportUser = Depends(security.require_permission("fixed_asset_lifecycle:export"))


def tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(400, "当前用户缺少租户上下文")
    return user.tenant_id


def scope(user: User) -> Optional[int]:
    return None if user.is_superuser else user.tenant_id


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
