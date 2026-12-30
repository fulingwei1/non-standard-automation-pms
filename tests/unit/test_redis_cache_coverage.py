# -*- coding: utf-8 -*-
"""redis_cache单元测试"""
from app.services.cache.redis_cache import CacheKeys

class TestCacheKeysInit:
    def test_init_with_db(self):
        service = CacheKeys()
        assert service is not None
