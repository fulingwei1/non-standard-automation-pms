# -*- coding: utf-8 -*-
"""角色工作台访问控制：多角色并集、权限码、超管与租户隔离。"""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole
from app.services.role_workbench.access import (
    can_access_workbench,
    get_user_role_codes,
    require_workbench_access,
)


def _mk_user(db: Session, tenant_id: int, *, is_superuser: bool = False) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"rwba_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=marker,
        is_active=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _get_or_create_role(db: Session, code: str, tenant_id: int | None = None) -> Role:
    existing = db.query(Role).filter(Role.role_code == code).first()
    if existing:
        return existing
    role = Role(
        role_code=code,
        role_name=code,
        tenant_id=tenant_id,
        is_active=True,
    )
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


def _bind(db: Session, user: User, role: Role) -> None:
    existing = (
        db.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role_id == role.id)
        .first()
    )
    if existing:
        return
    db.add(UserRole(user_id=user.id, role_id=role.id, tenant_id=user.tenant_id))
    db.commit()


def _mk_perm(db: Session, code: str) -> ApiPermission:
    existing = db.query(ApiPermission).filter(ApiPermission.perm_code == code).first()
    if existing:
        return existing
    perm = ApiPermission(
        perm_code=code,
        perm_name=code,
        module="WORKBENCH",
        action="VIEW",
        permission_type="API",
        is_active=True,
        is_system=True,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)
    return perm


def test_multi_role_union_access(db_session: Session):
    user = _mk_user(db_session, 501)
    pm = _get_or_create_role(db_session, "pm", 501)
    eng = _get_or_create_role(db_session, "me_engineer", 501)
    _bind(db_session, user, pm)
    _bind(db_session, user, eng)

    codes = get_user_role_codes(db_session, user)
    assert "pm" in codes
    assert "me_engineer" in codes
    assert can_access_workbench(db_session, user, "pm")
    assert can_access_workbench(db_session, user, "engineer")
    assert not can_access_workbench(db_session, user, "executive")


def test_permission_code_grants_workbench(db_session: Session):
    user = _mk_user(db_session, 502)
    sales = _get_or_create_role(db_session, f"sales_rwba_{uuid4().hex[:6]}", 502)
    # 角色码不在白名单，仅靠权限码放行
    _bind(db_session, user, sales)
    perm = _mk_perm(db_session, "workbench:executive")
    existing = (
        db_session.query(RoleApiPermission)
        .filter(
            RoleApiPermission.role_id == sales.id,
            RoleApiPermission.permission_id == perm.id,
        )
        .first()
    )
    if not existing:
        db_session.add(RoleApiPermission(role_id=sales.id, permission_id=perm.id))
        db_session.commit()

    assert can_access_workbench(db_session, user, "executive")
    assert not can_access_workbench(db_session, user, "pm")


def test_superuser_access_all(db_session: Session):
    user = _mk_user(db_session, 503, is_superuser=True)
    assert can_access_workbench(db_session, user, "pm")
    assert can_access_workbench(db_session, user, "engineer")
    assert can_access_workbench(db_session, user, "executive")


def test_require_workbench_access_forbidden(db_session: Session):
    user = _mk_user(db_session, 504)
    role = _get_or_create_role(db_session, f"sales_deny_{uuid4().hex[:6]}", 504)
    _bind(db_session, user, role)
    with pytest.raises(HTTPException) as exc:
        require_workbench_access(db_session, user, "executive")
    assert exc.value.status_code == 403


def test_role_bindings_isolated_between_users(db_session: Session):
    """用户仅通过自身 user_roles 绑定获得访问，互不影响。"""
    user_a = _mk_user(db_session, 505)
    user_b = _mk_user(db_session, 506)
    role_pm = _get_or_create_role(db_session, "pmc", 505)
    role_boss = _get_or_create_role(db_session, "chairman", 506)
    _bind(db_session, user_a, role_pm)
    _bind(db_session, user_b, role_boss)

    assert can_access_workbench(db_session, user_a, "pm")
    assert not can_access_workbench(db_session, user_a, "executive")
    assert can_access_workbench(db_session, user_b, "executive")
    assert not can_access_workbench(db_session, user_b, "pm")
