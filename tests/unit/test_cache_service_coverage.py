# -*- coding: utf-8 -*-
"""cache_service单元测试"""
from app.services.cache_service import CacheService

class TestCacheServiceInit:
    def test_init_with_db(self):
        service = CacheService()
        assert service is not None
        assert hasattr(service, 'redis_client')
