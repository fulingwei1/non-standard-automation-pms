# -*- coding: utf-8 -*-
"""覆盖人事权限、离职吊销、SOD、角色提权与导入密码等 5 大修复项。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy.orm import Session

from app.core.auth import create_access_token, get_current_user
from app.core.config import settings
from app.core.permissions.timesheet import is_timesheet_admin
from app.models.organization import Employee, HrTransaction
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole
from app.schemas.auth import UserCreate, validate_password_strength
from app.services.hr_offboarding_service import deactivate_bound_users_and_revoke
from app.services.sod_access_review.guard import SodGuardService
from app.services.user_import_service import UserImportService
from app.utils.pinyin_utils import generate_initial_password

# MagicMock 仅用于 import 服务单测；业务对象避免用 MagicMock 以免 is_system_admin 误判


def _headers(user: User) -> dict[str, str]:
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _ensure_perm(db: Session, code: str) -> ApiPermission:
    row = db.query(ApiPermission).filter(ApiPermission.perm_code == code).first()
    if row:
        return row
    row = ApiPermission(
        perm_code=code,
        perm_name=code,
        module=code.split(":", 1)[0],
        action=code.split(":", 1)[-1],
        permission_type="API",
        is_system=True,
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def _user_with_perms(
    db: Session,
    username: str,
    codes: list[str],
    *,
    tenant_id: int = 1,
    is_superuser: bool = False,
) -> User:
    user = User(
        username=username,
        password_hash="x",
        auth_type="password",
        is_active=True,
        is_superuser=is_superuser,
        tenant_id=tenant_id,
    )
    db.add(user)
    db.flush()
    if codes:
        role = Role(
            role_code=f"R_{username}",
            role_name=f"角色-{username}",
            tenant_id=tenant_id,
            is_active=True,
            is_system=False,
        )
        db.add(role)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))
        for code in codes:
            perm = _ensure_perm(db, code)
            db.add(RoleApiPermission(role_id=role.id, permission_id=perm.id))
    db.flush()
    return user


@pytest.mark.unit
def test_hr_approve_rejects_read_only_permission(client: TestClient, db: Session):
    reader = _user_with_perms(db, "hr_reader_only", ["hr:read"])
    employee = Employee(
        employee_code="E_SOD_01",
        name="张三",
        department="人事",
        role="专员",
        is_active=True,
        tenant_id=1,
    )
    db.add(employee)
    db.flush()
    tx = HrTransaction(
        employee_id=employee.id,
        transaction_type="confirmation",
        transaction_date=datetime.now().date(),
        status="pending",
        applicant_id=reader.id,
        tenant_id=1,
    )
    db.add(tx)
    db.commit()

    resp = client.put(
        f"{settings.API_V1_PREFIX}/hr/transactions/{tx.id}/approve",
        headers=_headers(reader),
    )
    assert resp.status_code == 403


@pytest.mark.unit
def test_hr_self_approve_rejected(client: TestClient, db: Session):
    approver = _user_with_perms(db, "hr_approver_self", ["hr:approve"])
    employee = Employee(
        employee_code="E_SOD_02",
        name="李四",
        department="人事",
        role="专员",
        is_active=True,
        tenant_id=1,
    )
    db.add(employee)
    db.flush()
    tx = HrTransaction(
        employee_id=employee.id,
        transaction_type="confirmation",
        transaction_date=datetime.now().date(),
        status="pending",
        applicant_id=approver.id,
        tenant_id=1,
    )
    db.add(tx)
    db.commit()

    resp = client.put(
        f"{settings.API_V1_PREFIX}/hr/transactions/{tx.id}/approve",
        headers=_headers(approver),
    )
    assert resp.status_code == 403
    assert "自己" in resp.json().get("detail", "")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_inactive_user_jwt_immediately_401(db: Session):
    user = User(
        username="inactive_jwt_user",
        password_hash="x",
        auth_type="password",
        is_active=True,
        tenant_id=1,
    )
    db.add(user)
    db.flush()
    token = create_access_token(data={"sub": str(user.id)})

    user.is_active = False
    user.token_revoked_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
        seconds=1
    )
    db.commit()

    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=token, db=db)
    assert exc.value.status_code == 401


@pytest.mark.unit
def test_delete_employee_deactivates_bound_user(client: TestClient, db: Session):
    actor = _user_with_perms(db, "hr_deleter", ["hr:read", "hr:update"])
    employee = Employee(
        employee_code="E_SOD_DEL",
        name="王五",
        department="研发",
        role="工程师",
        is_active=True,
        tenant_id=1,
    )
    db.add(employee)
    db.flush()
    bound = User(
        username="bound_emp_user",
        password_hash="x",
        auth_type="password",
        is_active=True,
        employee_id=employee.id,
        tenant_id=1,
    )
    db.add(bound)
    db.commit()

    resp = client.delete(
        f"{settings.API_V1_PREFIX}/org/employees/{employee.id}",
        headers=_headers(actor),
    )
    assert resp.status_code == 200
    db.refresh(bound)
    assert bound.is_active is False
    assert bound.token_revoked_at is not None


@pytest.mark.unit
def test_sod_blocks_conflicting_permission_assignment(db: Session):
    left = _ensure_perm(db, "purchase:create")
    right = _ensure_perm(db, "purchase:approve")
    role = Role(
        role_code="BUYER_AND_APPROVER",
        role_name="采购兼审批",
        tenant_id=1,
        is_active=True,
    )
    db.add(role)
    db.flush()
    guard = SodGuardService(db)
    conflicts = guard.check_permission_assignment(
        role.id, [left.id, right.id], tenant_id=1
    )
    assert conflicts
    with pytest.raises(HTTPException) as exc:
        guard.assert_no_conflict(conflicts, actor=None)
    assert exc.value.status_code == 403


@pytest.mark.unit
def test_custom_admin_role_does_not_elevate_me(client: TestClient, db: Session):
    user = User(
        username="fake_admin_user",
        password_hash="x",
        auth_type="password",
        is_active=True,
        is_superuser=False,
        tenant_id=1,
    )
    db.add(user)
    db.flush()
    role = Role(
        role_code="admin",
        role_name="管理员",
        tenant_id=1,
        is_active=True,
        is_system=False,
    )
    db.add(role)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()

    resp = client.get(f"{settings.API_V1_PREFIX}/auth/me", headers=_headers(user))
    assert resp.status_code == 200
    body = resp.json()
    data = body.get("data") or body
    assert data.get("is_superuser") is False


@pytest.mark.unit
def test_otd_scan_run_rejects_user_without_roles(client: TestClient, db: Session):
    user = User(
        username="otd_no_role",
        password_hash="x",
        auth_type="password",
        is_active=True,
        is_superuser=False,
        tenant_id=1,
    )
    db.add(user)
    db.commit()

    resp = client.post(
        f"{settings.API_V1_PREFIX}/otd/scan/run",
        headers=_headers(user),
    )
    assert resp.status_code == 403


@pytest.mark.unit
def test_timesheet_admin_fail_closed_without_roles():
    from types import SimpleNamespace

    user = SimpleNamespace(
        id=99,
        username="no_role_user",
        is_superuser=False,
        is_tenant_admin=False,
        tenant_id=1,
        roles=[],
    )
    assert is_timesheet_admin(user) is False


@pytest.mark.unit
def test_import_no_longer_defaults_to_123456():
    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.flush = MagicMock()
    row = pd.Series(
        {
            "username": "import_user_x",
            "real_name": "导入用户",
            "email": "import_x@example.com",
        }
    )
    with patch("app.services.user_import_service.get_password_hash") as mock_hash:
        mock_hash.return_value = "hashed"
        user = UserImportService.create_user_from_row(mock_db, row, operator_id=1)
        called_password = mock_hash.call_args[0][0]
        assert called_password != "123456"
        validate_password_strength(called_password)
        assert getattr(user, "must_change_password", False) is True


@pytest.mark.unit
def test_user_create_rejects_weak_password():
    with pytest.raises(ValueError):
        UserCreate(username="weakuser01", password="12345678")


@pytest.mark.unit
def test_generate_initial_password_meets_complexity():
    for _ in range(5):
        validate_password_strength(generate_initial_password())


@pytest.mark.unit
def test_sod_tenant_isolation(db: Session):
    guard = SodGuardService(db)
    guard.ensure_rules_seeded(tenant_id=101)
    guard.ensure_rules_seeded(tenant_id=202)
    from app.models.sod_access_review import SodConflictRule

    t1 = (
        db.query(SodConflictRule)
        .filter(SodConflictRule.tenant_id == 101)
        .count()
    )
    t2 = (
        db.query(SodConflictRule)
        .filter(SodConflictRule.tenant_id == 202)
        .count()
    )
    assert t1 > 0
    assert t2 > 0


@pytest.mark.unit
@pytest.mark.asyncio
async def test_deactivate_sets_token_revoked_at(db: Session):
    employee = Employee(
        employee_code="E_REV",
        name="赵六",
        department="测试",
        role="岗",
        is_active=True,
        tenant_id=1,
    )
    db.add(employee)
    db.flush()
    user = User(
        username="to_revoke",
        password_hash="x",
        auth_type="password",
        is_active=True,
        employee_id=employee.id,
        tenant_id=1,
    )
    db.add(user)
    db.flush()
    result = deactivate_bound_users_and_revoke(db, employee_id=employee.id, actor_id=1)
    db.commit()
    db.refresh(user)
    assert result["deactivated_user_count"] == 1
    assert user.is_active is False
    assert user.token_revoked_at is not None

    # 旧 token iat 早于吊销时间 -> 401
    old_token = jwt.encode(
        {
            "sub": str(user.id),
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            "iat": datetime.now(timezone.utc) - timedelta(hours=1),
            "jti": "old-jti",
            "token_type": "access",
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=old_token, db=db)
    assert exc.value.status_code == 401
