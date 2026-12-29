# -*- coding: utf-8 -*-
"""验收止损 API 公共依赖。"""

from fastapi import HTTPException, status

from app.models.user import User


def require_tenant_id(current_user: User) -> int:
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前用户缺少租户上下文",
        )
    return int(tenant_id)
