# -*- coding: utf-8 -*-
"""
实用测试：PermissionService权限服务。
这些测试基于实际接口创建，确保可以运行。
"""

import pytest
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.base import get_session
from app.models.organization import Employee
from app.models.user import ApiPermission, Role, RoleApiPermission, User
from app.services.cache_service import CacheService
from app.services.permission_service import PermissionService


@pytest.fixture(autouse=True)
def reset_permission_cache():
    """清掉权限引擎的进程级内存缓存。

    每个用例都是新临时库、user_id 从 1 开始，缓存键 perm:tsystem:user:1 会把
    上一个用例（或同进程其他文件）的权限当成当前用户的。
    """
    CacheService._shared_memory_cache.clear()
    yield
    CacheService._shared_memory_cache.clear()


@pytest.fixture(scope="function")
def test_employee(db_session: Session):
    """创建测试员工用户。"""
    employee = Employee(
        name="Test Engineer",
        employee_code="E001",
        department="研发部",
        employment_status="active",
    )
    db_session.add(employee)
    db_session.commit()
    db_session.refresh(employee)
    return employee


@pytest.fixture(scope="function")
def test_user_with_role(db_session: Session, test_employee):
    """创建带角色的测试用户。"""
    # 创建角色
    role = Role(
        role_name="Test Role",
        role_code="TEST_ROLE",
        is_active=True,
    )
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)

    # 创建权限
    perm1 = ApiPermission(
        perm_name="test:project:read",
        perm_code="project:read",
        module="PROJECT",
        action="read",
    )
    db_session.add(perm1)
    db_session.commit()
    db_session.refresh(perm1)

    # 创建角色权限关联
    role_perm1 = RoleApiPermission(
        role_id=role.id,
        permission_id=perm1.id,
    )
    db_session.add(role_perm1)
    db_session.commit()

    user = User(
        username="testuser",
        password_hash=get_password_hash("testpass"),
        employee_id=test_employee.id,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Note: Many-to-many relationship might need UserRole table
    from app.models.user import UserRole

    user_role = UserRole(user_id=user.id, role_id=role.id)
    db_session.add(user_role)
    db_session.commit()

    return user


class TestPermissionService:
    """PermissionService权限服务测试。"""

    def test_check_permission_superuser_has_all(self, db_session: Session, test_user_with_role):
        """测试超级用户拥有所有权限。"""
        # 将用户设为超级用户
        db_session.query(User).filter(User.id == test_user_with_role.id).update(
            {"is_superuser": True}
        )
        db_session.commit()

        result = PermissionService.check_permission(
            db_session, test_user_with_role.id, "project:read", test_user_with_role
        )
        assert result is True

    def test_check_permission_user_has_permission(self, db_session: Session, test_user_with_role):
        """测试用户有特定权限。"""
        result = PermissionService.check_permission(
            db_session, test_user_with_role.id, "project:read", test_user_with_role
        )
        assert result is True

        # 测试无权限
        result = PermissionService.check_permission(
            db_session, test_user_with_role.id, "project:delete", test_user_with_role
        )
        assert result is False

    def test_check_permission_user_no_user(self, db_session: Session):
        """测试不存在的用户没有权限。"""
        result = PermissionService.check_permission(db_session, 9999, "project:read")
        assert result is False

    def test_get_user_permissions_basic(self, db_session: Session, test_user_with_role):
        """测试获取用户基本权限。"""
        # 创建权限
        perm = ApiPermission(
            perm_name="test:project:write",
            perm_code="project:write",
            module="PROJECT",
            action="write",
        )
        db_session.add(perm)
        db_session.commit()
        db_session.refresh(perm)

        # Associate with role
        test_role = db_session.query(Role).first()  # Should be the one from fixture
        role_perm = RoleApiPermission(role_id=test_role.id, permission_id=perm.id)
        db_session.add(role_perm)
        db_session.commit()

        result = PermissionService.get_user_permissions(db_session, test_user_with_role.id)
        assert "project:write" in result

    def test_get_user_effective_roles_with_roles(self, db_session: Session, test_user_with_role):
        """测试用户的有效角色。"""
        result = PermissionService.get_user_effective_roles(db_session, test_user_with_role.id)
        assert len(result) > 0

    def test_check_any_permission_specific_permission(
        self, db_session: Session, test_user_with_role
    ):
        """测试普通用户有特定权限返回True。"""
        result = PermissionService.check_any_permission(
            db_session, test_user_with_role.id, ["project:read"], test_user_with_role
        )
        assert result is True
