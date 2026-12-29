# -*- coding: utf-8 -*-
"""permission_service单元测试"""
from app.services.permission_management.permission_service import PermissionService


class TestPermissionServiceInit:
    def test_static_api_available(self):
        assert hasattr(PermissionService, "check_permission")
        assert hasattr(PermissionService, "get_user_permissions")
