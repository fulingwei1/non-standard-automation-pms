# -*- coding: utf-8 -*-
"""permission_audit_service单元测试"""
from app.services.permission_management.permission_audit_service import PermissionAuditService

class TestPermissionAuditServiceInit:
    def test_init_with_db(self):
        service = PermissionAuditService()
        assert service is not None
