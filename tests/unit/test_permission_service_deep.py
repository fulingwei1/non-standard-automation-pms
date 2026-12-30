# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 权限服务"""
from unittest.mock import MagicMock, patch

from app.models.user import User
from app.services.permission_service import PermissionService


class TestPermissionServiceBusinessLogic:
    """权限服务业务逻辑测试"""

    def test_check_permission(self):
        db = MagicMock()
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = 1

        with patch(
            "app.core.permission_engine.load_permissions",
            return_value={"project:read"},
        ):
            result = PermissionService.check_permission(
                db, 1, "project:read", user=user
            )

        assert result is True

    def test_check_any_permission(self):
        db = MagicMock()
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = 1

        with patch(
            "app.core.permission_engine.load_permissions",
            return_value={"project:read"},
        ):
            result = PermissionService.check_any_permission(
                db, 1, ["ecn:approve", "project:read"], user=user
            )

        assert result is True
