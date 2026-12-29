# -*- coding: utf-8 -*-
"""角色工作台访问控制：角色码并集 + workbench:* 权限 + 超管放行。"""

from __future__ import annotations

from typing import Iterable, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import Role, User, UserRole

WORKBENCH_PERMISSIONS = {
    "pm": "workbench:pm",
    "engineer": "workbench:engineer",
    "executive": "workbench:executive",
}

EXECUTIVE_ROLE_CODES = {
    "chairman",
    "gm",
    "vp",
    "vice_chairman",
    "pmo_dir",
    "pmo_director",
    "project_dept_manager",
}

PM_ROLE_CODES = {"pm", "pmc"}

ENGINEER_ROLE_CODES = {
    "rd_engineer",
    "me_engineer",
    "ee_engineer",
    "sw_engineer",
    "te_engineer",
    "me_leader",
    "ee_leader",
    "te_leader",
    "tech_dev_manager",
    "me_dept_manager",
    "ee_dept_manager",
    "te_dept_manager",
    "me",
    "ee",
    "sw",
    "debug",
    "engineer",
}

ADMIN_ROLE_CODES = {"admin", "super_admin"}

ROLE_SET_BY_KEY = {
    "pm": PM_ROLE_CODES,
    "engineer": ENGINEER_ROLE_CODES,
    "executive": EXECUTIVE_ROLE_CODES,
}


def _normalize(code: Optional[str]) -> str:
    return str(code or "").strip().lower()


def get_user_role_codes(db: Session, user: User) -> Set[str]:
    """返回用户全部角色码（小写）。"""
    if not user or not getattr(user, "id", None):
        return set()
    rows = (
        db.query(Role.role_code)
        .join(UserRole, UserRole.role_id == Role.id)
        .filter(UserRole.user_id == user.id)
        .all()
    )
    codes = {_normalize(row.role_code) for row in rows if row.role_code}
    return {c for c in codes if c}


def is_admin_user(db: Session, user: User) -> bool:
    if not user:
        return False
    if getattr(user, "is_superuser", False):
        return True
    codes = get_user_role_codes(db, user)
    return bool(codes & ADMIN_ROLE_CODES)


def user_has_permission(user: User, perm_code: str) -> bool:
    """检查用户对象上已加载的 permissions 列表（若有）。"""
    if not perm_code:
        return False
    perms = getattr(user, "permissions", None) or []
    if isinstance(perms, Iterable):
        return perm_code in perms
    return False


def can_access_workbench(db: Session, user: User, key: str) -> bool:
    """是否可访问指定工作台。"""
    if key not in WORKBENCH_PERMISSIONS:
        return False
    if is_admin_user(db, user):
        return True
    codes = get_user_role_codes(db, user)
    if codes & ROLE_SET_BY_KEY.get(key, set()):
        return True
    # 权限码：优先用户对象，其次查库合并权限
    required = WORKBENCH_PERMISSIONS[key]
    if user_has_permission(user, required):
        return True
    try:
        from app.services.permission_service import PermissionService

        return bool(
            PermissionService.check_permission(db, user.id, required, user=user)
        )
    except Exception:
        return False


def require_workbench_access(db: Session, user: User, key: str) -> None:
    """无权限时抛出 403。"""
    if can_access_workbench(db, user, key):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"无权限访问工作台: {key}",
    )
