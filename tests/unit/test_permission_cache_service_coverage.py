# -*- coding: utf-8 -*-
"""permission_cache_service单元测试"""
from app.services.permission_management.permission_cache_service import PermissionCacheService

class TestPermissionCacheServiceInit:
    def test_init_with_db(self):
        service = PermissionCacheService()
        assert service is not None
