# -*- coding: utf-8 -*-
"""
租户级安全策略：管理员强制 2FA 等。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.user import User

FORCE_ADMIN_2FA_KEY = "force_admin_2fa"


def get_tenant_settings(tenant: Optional[Tenant]) -> Dict[str, Any]:
    if tenant is None:
        return {}
    settings = getattr(tenant, "settings", None) or {}
    return settings if isinstance(settings, dict) else {}


def is_force_admin_2fa_enabled(db: Session, tenant_id: Optional[int]) -> bool:
    if tenant_id is None:
        return False
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    settings = get_tenant_settings(tenant)
    return bool(settings.get(FORCE_ADMIN_2FA_KEY))


def set_force_admin_2fa(db: Session, tenant_id: int, enabled: bool) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise ValueError("租户不存在")
    settings = dict(get_tenant_settings(tenant))
    settings[FORCE_ADMIN_2FA_KEY] = bool(enabled)
    tenant.settings = settings
    db.add(tenant)
    return settings


def user_requires_admin_2fa(user: User) -> bool:
    """判断用户是否属于需要强制 2FA 的管理员范围。"""
    if getattr(user, "is_superuser", False):
        return True
    if getattr(user, "is_tenant_admin", False):
        return True
    roles = getattr(user, "roles", None)
    if not roles:
        return False
    if hasattr(roles, "all"):
        roles = roles.all()
    for ur in roles:
        role = getattr(ur, "role", ur)
        if getattr(role, "is_system", False) and (getattr(role, "role_code", "") or "").upper() == "ADMIN":
            return True
    return False


def get_admin_2fa_warning(db: Session, user: User) -> Optional[Dict[str, Any]]:
    """若租户开启强制管理员 2FA 且用户未启用，返回预警信息。"""
    if not user_requires_admin_2fa(user):
        return None
    if not is_force_admin_2fa_enabled(db, getattr(user, "tenant_id", None)):
        # 平台超管无租户时：不强制（由部署策略另行控制）
        if getattr(user, "is_superuser", False) and user.tenant_id is None:
            return None
        return None
    if getattr(user, "two_factor_enabled", False):
        return None
    return {
        "code": "ADMIN_2FA_REQUIRED",
        "message": "租户已强制管理员开启 TOTP 双因素认证，请尽快在安全设置中启用",
        "two_factor_enabled": False,
    }
